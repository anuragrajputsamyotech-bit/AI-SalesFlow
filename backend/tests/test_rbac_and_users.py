import asyncio
import json
import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import Depends, FastAPI, status
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.sql.dml import Update
from sqlalchemy.sql.selectable import Select

from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.db.database import get_db
from app.main import app
from app.modules.auth.dependencies import require_roles
from app.modules.auth.models import UserSession
from app.modules.users.models import User, UserRole
from app.modules.users.schemas import (
    UserCreateRequest,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)
from app.modules.users.service import (
    DuplicateEmailError,
    LastActiveAdminError,
    create_user,
    update_user,
    update_user_status,
)

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class _FakeResult:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def scalar_one(self) -> object:
        assert len(self._rows) == 1
        return self._rows[0]

    def scalar_one_or_none(self) -> object:
        assert len(self._rows) <= 1
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_FakeResult":
        return self

    def all(self) -> list[object]:
        return list(self._rows)


class _SharedUserStore:
    """Thread-safe in-memory PostgreSQL User/UserSession store."""

    def __init__(self, users: list[User], sessions: list[UserSession]) -> None:
        self.users = users
        self.sessions = sessions
        self.lock = threading.Lock()


class _FakeUsersPostgreSQLSession:
    """Session double compiling SQL against PostgreSQL and enforcing row locks."""

    def __init__(
        self,
        store: _SharedUserStore,
        *,
        fail_on_commit: Exception | None = None,
        events: list[str] | None = None,
        skip_email_precheck: bool = False,
        stale_identity_map: dict[uuid.UUID, User] | None = None,
        fresh_store_snapshots: dict[uuid.UUID, tuple[str, str, UserRole, bool]] | None = None,
    ) -> None:
        self.store = store
        self.fail_on_commit = fail_on_commit
        self.events = events if events is not None else []
        self.skip_email_precheck = skip_email_precheck
        self.stale_identity_map = stale_identity_map or {}
        self.fresh_store_snapshots = fresh_store_snapshots or {}
        self.auth_query_count = 0
        self.last_sql: str | None = None
        self.last_params: dict[str, object] = {}
        self._holds_lock = False
        self._pending_inserts: list[User] = []
        self._pending_session_revocations: list[tuple[uuid.UUID, datetime, str]] = []
        self._user_snapshots: dict[uuid.UUID, tuple[str, str, UserRole, bool, datetime]] = {}

    def _snapshot(self, user: User) -> None:
        if user.id not in self._user_snapshots:
            self._user_snapshots[user.id] = (
                user.full_name,
                user.email,
                user.role,
                user.is_active,
                user.updated_at,
            )

    def _acquire_lock(self) -> None:
        if not self._holds_lock:
            self.store.lock.acquire()
            self._holds_lock = True

    def execute(self, statement: object) -> _FakeResult:
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)
        self.last_sql = sql
        self.last_params = params

        if isinstance(statement, Select):
            # 1. Auth join query from get_current_user
            if "JOIN user_sessions ON user_sessions.user_id = users.id" in sql:
                self.auth_query_count += 1
                user_id = params["id_1"]
                session_id = params["id_2"]
                session_user_id = params["user_id_1"]
                now = params["expires_at_1"]
                for user in self.store.users:
                    if user.id != user_id or not user.is_active:
                        continue
                    for session in self.store.sessions:
                        if (
                            session.id == session_id
                            and session.user_id == user.id
                            and session.user_id == session_user_id
                            and session.revoked_at is None
                            and session.expires_at > now
                        ):
                            return _FakeResult([user])
                return _FakeResult([])

            # 2. Combined target + active admins lock query
            if (
                "FROM users" in sql
                and "users.role =" in sql
                and "users.is_active IS true" in sql
                and "ORDER BY users.id ASC FOR UPDATE" in sql
            ):
                assert statement._execution_options.get("populate_existing") is True
                self._acquire_lock()
                self._apply_populate_existing()
                target_id = params.get("id_1")
                locked_users = sorted(
                    [
                        u
                        for u in self.store.users
                        if u.id == target_id
                        or (u.role == UserRole.ADMIN and u.is_active)
                    ],
                    key=lambda u: u.id,
                )
                for candidate in locked_users:
                    self._snapshot(candidate)
                return _FakeResult(locked_users)

            # 3. Single-user lookup by id
            if "FROM users" in sql and "users.id =" in sql and "users.email =" not in sql:
                if "FOR UPDATE" in sql:
                    assert statement._execution_options.get("populate_existing") is True
                    self._acquire_lock()
                    self._apply_populate_existing()
                target_id = params["id_1"]
                matched = self.stale_identity_map.get(target_id) or next(
                    (u for u in self.store.users if u.id == target_id),
                    None,
                )
                if matched is not None:
                    self._snapshot(matched)
                return _FakeResult([matched] if matched is not None else [])

            # 4. Duplicate email lookup (with optional id != :id_1)
            if "FROM users" in sql and "users.email =" in sql:
                if self.skip_email_precheck:
                    return _FakeResult([])
                email_val = params["email_1"]
                excluded_id = params.get("id_1")
                matched = next(
                    (
                        u
                        for u in self.store.users
                        if u.email == email_val and u.id != excluded_id
                    ),
                    None,
                )
                return _FakeResult([matched] if matched is not None else [])

            # 5. Filtered user count or paginated listing
            if "FROM users" in sql:
                filtered = self._filter_users(sql, params)
                if "count(" in sql.lower():
                    return _FakeResult([len(filtered)])

                ordered = sorted(
                    filtered,
                    key=lambda u: (u.created_at, -u.id.int),
                    reverse=True,
                )
                limit = int(params["param_1"])
                offset = int(params.get("param_2", 0))
                return _FakeResult(ordered[offset : offset + limit])

        if isinstance(statement, Update):
            assert "UPDATE user_sessions" in sql
            self._pending_session_revocations.append(
                (params["user_id_1"], params["revoked_at"], params["revoked_reason"])
            )
            return _FakeResult([])

        raise AssertionError(f"Unexpected SQL statement: {sql}")

    def _apply_populate_existing(self) -> None:
        for uid, fresh_vals in self.fresh_store_snapshots.items():
            full_name, email, role, is_active = fresh_vals
            for target in (
                self.stale_identity_map.get(uid),
                next((u for u in self.store.users if u.id == uid), None),
            ):
                if target is not None:
                    target.full_name = full_name
                    target.email = email
                    target.role = role
                    target.is_active = is_active

    def _filter_users(self, sql: str, params: dict[str, object]) -> list[User]:
        result = list(self.store.users)
        if "ILIKE" in sql:
            raw_pattern = str(params["full_name_1"])
            inner = raw_pattern[1:-1] if raw_pattern.startswith("%") and raw_pattern.endswith("%") else raw_pattern
            term = (
                inner.replace("\\\\", "\x00")
                .replace("\\%", "%")
                .replace("\\_", "_")
                .replace("\x00", "\\")
                .lower()
            )
            result = [
                u
                for u in result
                if term in u.full_name.lower() or term in u.email.lower()
            ]
        if "users.role =" in sql:
            role_param = params["role_1"]
            result = [u for u in result if u.role == role_param]
        if "users.is_active IS true" in sql:
            result = [u for u in result if u.is_active is True]
        elif "users.is_active IS false" in sql:
            result = [u for u in result if u.is_active is False]
        return result

    def add(self, instance: User) -> None:
        self.events.append("add")
        if instance.id is None:
            instance.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        if instance.created_at is None:
            instance.created_at = now
        if instance.updated_at is None:
            instance.updated_at = now
        self._pending_inserts.append(instance)

    def refresh(self, instance: User) -> None:
        self.events.append("refresh")
        instance.updated_at = datetime.now(timezone.utc)

    def commit(self) -> None:
        self.events.append("commit")
        try:
            if self.fail_on_commit is not None:
                raise self.fail_on_commit
            for new_user in self._pending_inserts:
                if any(u.email == new_user.email for u in self.store.users):
                    raise IntegrityError(
                        "INSERT",
                        {},
                        SimpleNamespace(
                            sqlstate="23505",
                            diag=SimpleNamespace(constraint_name="uq_users_email"),
                        ),
                    )
                self.store.users.append(new_user)
            seen_emails: set[str] = set()
            for existing_user in self.store.users:
                if existing_user.email in seen_emails:
                    raise IntegrityError(
                        "UPDATE",
                        {},
                        SimpleNamespace(
                            sqlstate="23505",
                            diag=SimpleNamespace(constraint_name="uq_users_email"),
                        ),
                    )
                seen_emails.add(existing_user.email)
            for user_id, revoked_at, reason in self._pending_session_revocations:
                for session in self.store.sessions:
                    if session.user_id == user_id and session.revoked_at is None:
                        session.revoked_at = revoked_at
                        session.revoked_reason = reason
            self._pending_inserts.clear()
            self._pending_session_revocations.clear()
            self._user_snapshots.clear()
        finally:
            if self._holds_lock:
                self._holds_lock = False
                self.store.lock.release()

    def rollback(self) -> None:
        self.events.append("rollback")
        try:
            for user in self.store.users:
                if user.id in self._user_snapshots:
                    (
                        user.full_name,
                        user.email,
                        user.role,
                        user.is_active,
                        user.updated_at,
                    ) = self._user_snapshots[user.id]
            self._pending_inserts.clear()
            self._pending_session_revocations.clear()
            self._user_snapshots.clear()
        finally:
            if self._holds_lock:
                self._holds_lock = False
                self.store.lock.release()

    def close(self) -> None:
        if self._holds_lock:
            self._holds_lock = False
            self.store.lock.release()


async def _call_asgi(
    method: str,
    path: str,
    *,
    json_body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    query_string = b""
    clean_path = path
    if "?" in path:
        clean_path, raw_qs = path.split("?", 1)
        query_string = raw_qs.encode("ascii")

    body_bytes = (
        json.dumps(json_body).encode("utf-8") if json_body is not None else b""
    )
    request_headers: list[tuple[bytes, bytes]] = []
    if json_body is not None:
        request_headers.append((b"content-type", b"application/json"))
        request_headers.append((b"content-length", str(len(body_bytes)).encode("ascii")))
    for key, value in (headers or {}).items():
        request_headers.append(
            (key.lower().encode("latin-1"), value.encode("latin-1"))
        )

    scope: dict[str, object] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": clean_path,
        "raw_path": clean_path.encode("ascii"),
        "query_string": query_string,
        "headers": request_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    sent_request = False

    async def receive() -> dict[str, object]:
        nonlocal sent_request
        if not sent_request:
            sent_request = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    response_status = 500
    response_headers: dict[str, str] = {}
    body_chunks: list[bytes] = []

    async def send(message: dict[str, object]) -> None:
        nonlocal response_status, response_headers
        if message["type"] == "http.response.start":
            response_status = int(message["status"])
            response_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in message.get("headers", [])
            }
        elif message["type"] == "http.response.body":
            body_chunks.append(bytes(message.get("body", b"")))

    await app(scope, receive, send)
    raw_body = b"".join(body_chunks)
    parsed_body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    return response_status, response_headers, parsed_body


class RBACAndUsersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.addCleanup(app.dependency_overrides.clear)

        self.admin = self._make_user(
            full_name="Primary Admin",
            email="admin@aisalesflow.local",
            role=UserRole.ADMIN,
            created_offset_seconds=0,
        )
        self.manager = self._make_user(
            full_name="Aarav Manager",
            email="aarav.manager@aisalesflow.local",
            role=UserRole.SALES_MANAGER,
            created_offset_seconds=10,
        )
        self.executive = self._make_user(
            full_name="Priya Executive",
            email="priya.exec@aisalesflow.local",
            role=UserRole.SALES_EXECUTIVE,
            created_offset_seconds=20,
        )

        self.admin_session = self._make_session(self.admin.id)
        self.manager_session = self._make_session(self.manager.id)
        self.executive_session = self._make_session(self.executive.id)

        self.store = _SharedUserStore(
            [self.admin, self.manager, self.executive],
            [self.admin_session, self.manager_session, self.executive_session],
        )

    def _make_user(
        self,
        *,
        full_name: str,
        email: str,
        role: UserRole,
        is_active: bool = True,
        created_offset_seconds: int = 0,
    ) -> User:
        ts = self.now + timedelta(seconds=created_offset_seconds)
        return User(
            id=uuid.uuid4(),
            full_name=full_name,
            email=email,
            password_hash="$argon2id$v=19$m=65536,t=3,p=4$sensitivehashmustneverleak",
            role=role,
            is_active=is_active,
            created_at=ts,
            updated_at=ts,
        )

    def _make_session(self, user_id: uuid.UUID) -> UserSession:
        return UserSession(
            id=uuid.uuid4(),
            user_id=user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="a" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )

    def _token_for(self, user: User, session: UserSession) -> str:
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return create_access_token(user.id, session.id)

    def _request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json_body: dict[str, object] | None = None,
    ) -> tuple[int, dict[str, str], dict[str, object], _FakeUsersPostgreSQLSession]:
        fake_db = _FakeUsersPostgreSQLSession(self.store)

        def _override_db():
            try:
                yield fake_db
            finally:
                fake_db.close()

        app.dependency_overrides[get_db] = _override_db
        headers = {"Authorization": f"Bearer {token}"} if token is not None else None
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            st, resp_headers, body = asyncio.run(
                _call_asgi(method, path, json_body=json_body, headers=headers)
            )
        return st, resp_headers, body, fake_db

    def test_unauthenticated_requests_receive_401(self) -> None:
        endpoints = [
            ("POST", "/api/v1/users", {"full_name": "X", "email": "x@a.com", "password": "Password123!"}),
            ("GET", "/api/v1/users", None),
            ("GET", f"/api/v1/users/{self.executive.id}", None),
            ("PATCH", f"/api/v1/users/{self.executive.id}", {"full_name": "Updated"}),
            ("PATCH", f"/api/v1/users/{self.executive.id}/status", {"is_active": False}),
        ]
        for method, path, payload in endpoints:
            with self.subTest(method=method, path=path):
                st, headers, _, _ = self._request(method, path, token=None, json_body=payload)
                self.assertEqual(st, status.HTTP_401_UNAUTHORIZED)
                self.assertEqual(headers.get("www-authenticate"), "Bearer")

    def test_sales_manager_and_sales_executive_receive_403(self) -> None:
        non_admins = [
            ("sales_manager", self._token_for(self.manager, self.manager_session)),
            ("sales_executive", self._token_for(self.executive, self.executive_session)),
        ]
        endpoints = [
            ("POST", "/api/v1/users", {"full_name": "X", "email": "x@a.com", "password": "Password123!"}),
            ("GET", "/api/v1/users", None),
            ("GET", f"/api/v1/users/{self.executive.id}", None),
            ("PATCH", f"/api/v1/users/{self.executive.id}", {"full_name": "Updated"}),
            ("PATCH", f"/api/v1/users/{self.executive.id}/status", {"is_active": False}),
        ]
        for role_name, token in non_admins:
            for method, path, payload in endpoints:
                with self.subTest(role=role_name, method=method, path=path):
                    st, _, body, fake_db = self._request(
                        method,
                        path,
                        token=token,
                        json_body=payload,
                    )
                    self.assertEqual(st, status.HTTP_403_FORBIDDEN)
                    self.assertEqual(body, {"detail": "Insufficient permissions."})
                    self.assertEqual(fake_db.auth_query_count, 1)

    def test_admin_creates_users_hashes_password_and_never_exposes_hash(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)
        raw_pw = "ValidSalesPass!2026"

        st, _, body, fake_db = self._request(
            "POST",
            "/api/v1/users",
            token=admin_token,
            json_body={
                "full_name": "  Rohan Sharma  ",
                "email": "  Rohan.Sharma@AiSalesFlow.LOCAL ",
                "password": raw_pw,
                "role": "sales_manager",
            },
        )
        self.assertEqual(st, status.HTTP_201_CREATED)
        self.assertEqual(fake_db.auth_query_count, 1)
        self.assertEqual(body["full_name"], "Rohan Sharma")
        self.assertEqual(body["email"], "rohan.sharma@aisalesflow.local")
        self.assertEqual(body["role"], "sales_manager")
        self.assertTrue(body["is_active"])
        self.assertNotIn("password", json.dumps(body))
        self.assertNotIn("password_hash", json.dumps(body))

        created_user = self.store.users[-1]
        self.assertNotEqual(created_user.password_hash, raw_pw)
        self.assertTrue(created_user.password_hash.startswith("$argon2id$"))
        self.assertTrue(verify_password(raw_pw, created_user.password_hash))

        # Cannot create an Admin via POST /api/v1/users
        st_admin, _, _, _ = self._request(
            "POST",
            "/api/v1/users",
            token=admin_token,
            json_body={
                "full_name": "Rogue Admin",
                "email": "rogue@aisalesflow.local",
                "password": raw_pw,
                "role": "admin",
            },
        )
        self.assertEqual(st_admin, status.HTTP_422_UNPROCESSABLE_CONTENT)

    def test_duplicate_email_returns_409_and_invalid_password_returns_422(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)

        st_dup, _, _, _ = self._request(
            "POST",
            "/api/v1/users",
            token=admin_token,
            json_body={
                "full_name": "Duplicate Exec",
                "email": "  PRIYA.EXEC@aisalesflow.local ",
                "password": "StrongPassword!123",
                "role": "sales_executive",
            },
        )
        self.assertEqual(st_dup, status.HTTP_409_CONFLICT)

        for bad_pw in ("short7!", "a" * 129, "        "):
            with self.subTest(bad_pw_len=len(bad_pw)):
                st_pw, _, _, _ = self._request(
                    "POST",
                    "/api/v1/users",
                    token=admin_token,
                    json_body={
                        "full_name": "Bad Password User",
                        "email": "new.exec@aisalesflow.local",
                        "password": bad_pw,
                        "role": "sales_executive",
                    },
                )
                self.assertEqual(st_pw, status.HTTP_422_UNPROCESSABLE_CONTENT)

    def test_user_listing_search_filters_and_pagination(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)
        inactive_exec = self._make_user(
            full_name="Zara Inactive",
            email="zara.inactive@aisalesflow.local",
            role=UserRole.SALES_EXECUTIVE,
            is_active=False,
            created_offset_seconds=30,
        )
        self.store.users.append(inactive_exec)

        # Page 1, page_size 2
        st1, _, page1, _ = self._request(
            "GET",
            "/api/v1/users?page=1&page_size=2",
            token=admin_token,
        )
        self.assertEqual(st1, status.HTTP_200_OK)
        self.assertEqual(page1["total"], 4)
        self.assertEqual(page1["page"], 1)
        self.assertEqual(page1["page_size"], 2)
        self.assertEqual(page1["total_pages"], 2)
        self.assertEqual(len(page1["items"]), 2)
        self.assertNotIn("password_hash", json.dumps(page1))

        # Search by name or email + filter by role & active status
        st_search, _, filtered, _ = self._request(
            "GET",
            "/api/v1/users?search=priya&role=sales_executive&is_active=true",
            token=admin_token,
        )
        self.assertEqual(st_search, status.HTTP_200_OK)
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["items"][0]["email"], "priya.exec@aisalesflow.local")

    def test_get_user_detail_and_404(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)

        st_ok, _, body, _ = self._request(
            "GET",
            f"/api/v1/users/{self.manager.id}",
            token=admin_token,
        )
        self.assertEqual(st_ok, status.HTTP_200_OK)
        self.assertEqual(body["id"], str(self.manager.id))
        self.assertEqual(body["role"], "sales_manager")
        self.assertNotIn("password_hash", body)

        st_missing, _, _, _ = self._request(
            "GET",
            f"/api/v1/users/{uuid.uuid4()}",
            token=admin_token,
        )
        self.assertEqual(st_missing, status.HTTP_404_NOT_FOUND)

    def test_update_user_fields_and_disallow_id_password_and_duplicate_email(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)

        st_ok, _, body, _ = self._request(
            "PATCH",
            f"/api/v1/users/{self.executive.id}",
            token=admin_token,
            json_body={
                "full_name": "Priya Senior Manager",
                "email": "  PRIYA.SENIOR@AiSalesFlow.local ",
                "role": "sales_manager",
            },
        )
        self.assertEqual(st_ok, status.HTTP_200_OK)
        self.assertEqual(body["full_name"], "Priya Senior Manager")
        self.assertEqual(body["email"], "priya.senior@aisalesflow.local")
        self.assertEqual(body["role"], "sales_manager")
        self.assertNotIn("password_hash", body)

        # Duplicate email rejected with 409
        st_dup, _, _, _ = self._request(
            "PATCH",
            f"/api/v1/users/{self.executive.id}",
            token=admin_token,
            json_body={"email": self.manager.email},
        )
        self.assertEqual(st_dup, status.HTTP_409_CONFLICT)

        # Changing ID or password or empty update is rejected with 422
        for bad_payload in (
            {"id": str(uuid.uuid4()), "full_name": "Hack"},
            {"password": "NewPassword123!"},
            {"password_hash": "$argon2id$fake"},
            {},
            {"full_name": None},
        ):
            with self.subTest(bad_payload=bad_payload):
                st_bad, _, _, _ = self._request(
                    "PATCH",
                    f"/api/v1/users/{self.executive.id}",
                    token=admin_token,
                    json_body=bad_payload,
                )
                self.assertEqual(st_bad, status.HTTP_422_UNPROCESSABLE_CONTENT)

    def test_user_activation_deactivation_and_session_revocation(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)

        st_off, _, body_off, _ = self._request(
            "PATCH",
            f"/api/v1/users/{self.executive.id}/status",
            token=admin_token,
            json_body={"is_active": False},
        )
        self.assertEqual(st_off, status.HTTP_200_OK)
        self.assertFalse(body_off["is_active"])
        self.assertIsNotNone(self.executive_session.revoked_at)
        self.assertEqual(self.executive_session.revoked_reason, "user_deactivated")

        st_on, _, body_on, _ = self._request(
            "PATCH",
            f"/api/v1/users/{self.executive.id}/status",
            token=admin_token,
            json_body={"is_active": True},
        )
        self.assertEqual(st_on, status.HTTP_200_OK)
        self.assertTrue(body_on["is_active"])

    def test_self_deactivation_and_last_active_admin_protection(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)

        # Self-deactivation returns 400
        st_self, _, _, _ = self._request(
            "PATCH",
            f"/api/v1/users/{self.admin.id}/status",
            token=admin_token,
            json_body={"is_active": False},
        )
        self.assertEqual(st_self, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(self.admin.is_active)

        # Another active Admin attempting to deactivate the sole remaining active Admin (if only 1)
        other_admin_id = uuid.uuid4()
        st_last, _, _, _ = self._request(
            "PATCH",
            f"/api/v1/users/{self.admin.id}",
            token=admin_token,
            json_body={"role": "sales_executive"},
        )
        self.assertEqual(st_last, status.HTTP_409_CONFLICT)

        # Direct service call with a different acting_admin_id when self.admin is the sole active admin
        fake_db = _FakeUsersPostgreSQLSession(self.store)
        with self.assertRaises(LastActiveAdminError):
            try:
                update_user_status(
                    db=fake_db,  # type: ignore[arg-type]
                    user_id=self.admin.id,
                    status_data=UserStatusUpdateRequest(is_active=False),
                    acting_admin_id=other_admin_id,
                )
            finally:
                fake_db.close()
        self.assertTrue(self.admin.is_active)

    def test_concurrent_deactivation_of_last_two_admins_preserves_one_admin(self) -> None:
        second_admin = self._make_user(
            full_name="Second Admin",
            email="admin2@aisalesflow.local",
            role=UserRole.ADMIN,
        )
        acting_third_admin_id = uuid.uuid4()
        self.store.users.append(second_admin)

        barrier = threading.Barrier(2)
        outcomes: list[object] = []
        outcomes_lock = threading.Lock()

        def deactivate_target(target_id: uuid.UUID) -> None:
            db = _FakeUsersPostgreSQLSession(self.store)
            barrier.wait(timeout=5)
            try:
                res: object = update_user_status(
                    db=db,  # type: ignore[arg-type]
                    user_id=target_id,
                    status_data=UserStatusUpdateRequest(is_active=False),
                    acting_admin_id=acting_third_admin_id,
                )
            except LastActiveAdminError as exc:
                res = exc
            finally:
                db.close()
            with outcomes_lock:
                outcomes.append(res)

        t1 = threading.Thread(target=deactivate_target, args=(self.admin.id,))
        t2 = threading.Thread(target=deactivate_target, args=(second_admin.id,))
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        successes = [o for o in outcomes if isinstance(o, User)]
        failures = [o for o in outcomes if isinstance(o, LastActiveAdminError)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 1)

        remaining_active_admins = [
            u for u in self.store.users if u.role == UserRole.ADMIN and u.is_active
        ]
        self.assertEqual(len(remaining_active_admins), 1)

    def test_transaction_rollback_on_database_failures(self) -> None:
        # Create rollback
        create_events: list[str] = []
        create_db = _FakeUsersPostgreSQLSession(
            self.store,
            fail_on_commit=SQLAlchemyError("create commit failed"),
            events=create_events,
        )
        initial_count = len(self.store.users)
        with self.assertRaises(SQLAlchemyError):
            create_user(
                create_db,  # type: ignore[arg-type]
                UserCreateRequest(
                    full_name="Rollback Exec",
                    email="rollback@aisalesflow.local",
                    password="StrongPassword!123",
                    role=UserRole.SALES_EXECUTIVE,
                ),
            )
        self.assertIn("rollback", create_events)
        self.assertEqual(len(self.store.users), initial_count)

        # Update rollback
        update_events: list[str] = []
        update_db = _FakeUsersPostgreSQLSession(
            self.store,
            fail_on_commit=SQLAlchemyError("update commit failed"),
            events=update_events,
        )
        with self.assertRaises(SQLAlchemyError):
            try:
                update_user(
                    update_db,  # type: ignore[arg-type]
                    self.executive.id,
                    UserUpdateRequest(full_name="Should Not Persist"),
                )
            finally:
                update_db.close()
        self.assertIn("rollback", update_events)
        self.assertEqual(self.executive.full_name, "Priya Executive")

        # Status rollback
        status_events: list[str] = []
        status_db = _FakeUsersPostgreSQLSession(
            self.store,
            fail_on_commit=SQLAlchemyError("status commit failed"),
            events=status_events,
        )
        with self.assertRaises(SQLAlchemyError):
            try:
                update_user_status(
                    status_db,  # type: ignore[arg-type]
                    self.executive.id,
                    UserStatusUpdateRequest(is_active=False),
                    acting_admin_id=self.admin.id,
                )
            finally:
                status_db.close()
        self.assertIn("rollback", status_events)
        self.assertTrue(self.executive.is_active)
        self.assertIsNone(self.executive_session.revoked_at)

    def test_openapi_users_endpoints_and_no_password_hash_exposed(self) -> None:
        spec = app.openapi()
        for path in (
            "/api/v1/users",
            "/api/v1/users/{user_id}",
            "/api/v1/users/{user_id}/status",
        ):
            self.assertIn(path, spec["paths"])

        schemas = spec["components"]["schemas"]
        self.assertNotIn("password_hash", schemas["UserManagementResponse"]["properties"])
        self.assertNotIn("password", schemas["UserManagementResponse"]["properties"])
        self.assertNotIn("password", schemas["UserUpdateRequest"]["properties"])
        self.assertNotIn("id", schemas["UserUpdateRequest"]["properties"])

    def test_concurrent_manager_promotion_vs_admin_demotion(self) -> None:
        for _attempt in range(5):
            self.setUp()
            barrier = threading.Barrier(2)
            outcomes: list[tuple[str, object]] = []
            outcomes_lock = threading.Lock()

            def promote_manager() -> None:
                db = _FakeUsersPostgreSQLSession(self.store)
                barrier.wait(timeout=5)
                try:
                    res: object = update_user(
                        db=db,  # type: ignore[arg-type]
                        user_id=self.manager.id,
                        update_data=UserUpdateRequest(role=UserRole.ADMIN),
                    )
                except Exception as exc:
                    res = exc
                finally:
                    db.close()
                with outcomes_lock:
                    outcomes.append(("promote", res))

            def demote_admin() -> None:
                db = _FakeUsersPostgreSQLSession(self.store)
                barrier.wait(timeout=5)
                try:
                    res: object = update_user(
                        db=db,  # type: ignore[arg-type]
                        user_id=self.admin.id,
                        update_data=UserUpdateRequest(role=UserRole.SALES_EXECUTIVE),
                    )
                except Exception as exc:
                    res = exc
                finally:
                    db.close()
                with outcomes_lock:
                    outcomes.append(("demote", res))

            t1 = threading.Thread(target=promote_manager)
            t2 = threading.Thread(target=demote_admin)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)

            outcome_map = dict(outcomes)
            self.assertIsInstance(outcome_map["promote"], User)
            active_admins = [
                u for u in self.store.users if u.role == UserRole.ADMIN and u.is_active
            ]
            self.assertGreaterEqual(len(active_admins), 1)
            if isinstance(outcome_map["demote"], LastActiveAdminError):
                self.assertEqual(self.admin.role, UserRole.ADMIN)

    def test_concurrent_manager_promotion_vs_admin_deactivation(self) -> None:
        for _attempt in range(5):
            self.setUp()
            acting_other_admin_id = uuid.uuid4()
            barrier = threading.Barrier(2)
            outcomes: list[tuple[str, object]] = []
            outcomes_lock = threading.Lock()

            def promote_manager() -> None:
                db = _FakeUsersPostgreSQLSession(self.store)
                barrier.wait(timeout=5)
                try:
                    res: object = update_user(
                        db=db,  # type: ignore[arg-type]
                        user_id=self.manager.id,
                        update_data=UserUpdateRequest(role=UserRole.ADMIN),
                    )
                except Exception as exc:
                    res = exc
                finally:
                    db.close()
                with outcomes_lock:
                    outcomes.append(("promote", res))

            def deactivate_admin() -> None:
                db = _FakeUsersPostgreSQLSession(self.store)
                barrier.wait(timeout=5)
                try:
                    res: object = update_user_status(
                        db=db,  # type: ignore[arg-type]
                        user_id=self.admin.id,
                        status_data=UserStatusUpdateRequest(is_active=False),
                        acting_admin_id=acting_other_admin_id,
                    )
                except Exception as exc:
                    res = exc
                finally:
                    db.close()
                with outcomes_lock:
                    outcomes.append(("deactivate", res))

            t1 = threading.Thread(target=promote_manager)
            t2 = threading.Thread(target=deactivate_admin)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)

            outcome_map = dict(outcomes)
            self.assertIsInstance(outcome_map["promote"], User)
            active_admins = [
                u for u in self.store.users if u.role == UserRole.ADMIN and u.is_active
            ]
            self.assertGreaterEqual(len(active_admins), 1)
            if isinstance(outcome_map["deactivate"], LastActiveAdminError):
                self.assertTrue(self.admin.is_active)

    def test_identity_map_refresh_after_acquiring_for_update(self) -> None:
        # Simulate a stale cached User in the session identity map before lock acquisition:
        # manager was previously Sales Manager, but concurrently became the sole active Admin.
        self.admin.is_active = False
        stale_manager = User(
            id=self.manager.id,
            full_name="Stale Manager Name",
            email="stale@aisalesflow.local",
            password_hash=self.manager.password_hash,
            role=UserRole.SALES_MANAGER,
            is_active=True,
        )
        fresh_snapshot = {
            self.manager.id: (
                "Promoted Sole Admin",
                "promoted.admin@aisalesflow.local",
                UserRole.ADMIN,
                True,
            )
        }

        # Demotion must refresh the stale cached user and raise LastActiveAdminError
        demote_db = _FakeUsersPostgreSQLSession(
            self.store,
            stale_identity_map={self.manager.id: stale_manager},
            fresh_store_snapshots=fresh_snapshot,
        )
        with self.assertRaises(LastActiveAdminError):
            try:
                update_user(
                    demote_db,  # type: ignore[arg-type]
                    self.manager.id,
                    UserUpdateRequest(role=UserRole.SALES_EXECUTIVE),
                )
            finally:
                demote_db.close()
        self.assertEqual(self.manager.role, UserRole.ADMIN)
        self.assertEqual(self.manager.full_name, "Promoted Sole Admin")

        # Deactivation must also refresh the stale cached user and raise LastActiveAdminError
        deactivate_db = _FakeUsersPostgreSQLSession(
            self.store,
            stale_identity_map={self.manager.id: stale_manager},
            fresh_store_snapshots=fresh_snapshot,
        )
        with self.assertRaises(LastActiveAdminError):
            try:
                update_user_status(
                    deactivate_db,  # type: ignore[arg-type]
                    self.manager.id,
                    UserStatusUpdateRequest(is_active=False),
                    acting_admin_id=uuid.uuid4(),
                )
            finally:
                deactivate_db.close()
        self.assertTrue(self.manager.is_active)

    def test_search_escapes_sql_like_wildcards(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)
        pct_user = self._make_user(
            full_name="100% Closer",
            email="pct@aisalesflow.local",
            role=UserRole.SALES_EXECUTIVE,
        )
        underscore_user = self._make_user(
            full_name="lead_owner",
            email="under_score@aisalesflow.local",
            role=UserRole.SALES_EXECUTIVE,
        )
        backslash_user = self._make_user(
            full_name="corp\\rep",
            email="backslash@aisalesflow.local",
            role=UserRole.SALES_EXECUTIVE,
        )
        self.store.users.extend([pct_user, underscore_user, backslash_user])

        cases = [
            ("%25", r"%\%%", "pct@aisalesflow.local"),
            ("_", r"%\_%", "under_score@aisalesflow.local"),
            ("%5C", "%\\\\%", "backslash@aisalesflow.local"),
        ]
        for query_val, expected_pattern, expected_email in cases:
            with self.subTest(query_val=query_val):
                st, _, body, fake_db = self._request(
                    "GET",
                    f"/api/v1/users?search={query_val}",
                    token=admin_token,
                )
                self.assertEqual(st, status.HTTP_200_OK)
                self.assertIn("ESCAPE '\\\\'", fake_db.last_sql or "")
                self.assertEqual(fake_db.last_params.get("full_name_1"), expected_pattern)
                self.assertEqual(body["total"], 1)
                self.assertEqual(body["items"][0]["email"], expected_email)

    def test_role_only_is_active_only_and_out_of_range_pagination(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)
        inactive_exec = self._make_user(
            full_name="Disabled Rep",
            email="disabled.rep@aisalesflow.local",
            role=UserRole.SALES_EXECUTIVE,
            is_active=False,
        )
        self.store.users.append(inactive_exec)

        st_role, _, role_body, _ = self._request(
            "GET",
            "/api/v1/users?role=sales_manager",
            token=admin_token,
        )
        self.assertEqual(st_role, status.HTTP_200_OK)
        self.assertEqual(role_body["total"], 1)
        self.assertEqual(role_body["items"][0]["email"], self.manager.email)

        st_inactive, _, inactive_body, _ = self._request(
            "GET",
            "/api/v1/users?is_active=false",
            token=admin_token,
        )
        self.assertEqual(st_inactive, status.HTTP_200_OK)
        self.assertEqual(inactive_body["total"], 1)
        self.assertEqual(inactive_body["items"][0]["email"], inactive_exec.email)

        st_empty_page, _, empty_body, _ = self._request(
            "GET",
            "/api/v1/users?page=99&page_size=2",
            token=admin_token,
        )
        self.assertEqual(st_empty_page, status.HTTP_200_OK)
        self.assertEqual(empty_body["items"], [])
        self.assertEqual(empty_body["total"], 4)
        self.assertEqual(empty_body["total_pages"], 2)

    def test_duplicate_email_integrity_error_maps_to_duplicate_email_error(self) -> None:
        # Simulate race condition bypassing the pre-check SELECT
        create_db = _FakeUsersPostgreSQLSession(self.store, skip_email_precheck=True)
        with self.assertRaises(DuplicateEmailError):
            create_user(
                create_db,  # type: ignore[arg-type]
                UserCreateRequest(
                    full_name="Raced Create",
                    email=self.executive.email,
                    password="StrongPassword!123",
                    role=UserRole.SALES_EXECUTIVE,
                ),
            )
        self.assertIn("rollback", create_db.events)

        update_db = _FakeUsersPostgreSQLSession(self.store, skip_email_precheck=True)
        with self.assertRaises(DuplicateEmailError):
            try:
                update_user(
                    update_db,  # type: ignore[arg-type]
                    self.executive.id,
                    UserUpdateRequest(email=self.manager.email),
                )
            finally:
                update_db.close()
        self.assertIn("rollback", update_db.events)

    def test_unrelated_integrity_error_is_reraised_and_rolled_back(self) -> None:
        unrelated_errors = [
            IntegrityError(
                "INSERT",
                {},
                SimpleNamespace(
                    sqlstate="23505",
                    diag=SimpleNamespace(constraint_name="uq_unrelated_constraint"),
                ),
            ),
            IntegrityError(
                "INSERT",
                {},
                SimpleNamespace(
                    sqlstate="23514",
                    diag=SimpleNamespace(constraint_name="ck_users_full_name_not_blank"),
                ),
            ),
        ]

        for err in unrelated_errors:
            with self.subTest(sqlstate=err.orig.sqlstate):
                create_db = _FakeUsersPostgreSQLSession(self.store, fail_on_commit=err)
                with self.assertRaises(IntegrityError):
                    create_user(
                        create_db,  # type: ignore[arg-type]
                        UserCreateRequest(
                            full_name="Unrelated Failure",
                            email="unrelated.fail@aisalesflow.local",
                            password="StrongPassword!123",
                            role=UserRole.SALES_EXECUTIVE,
                        ),
                    )
                self.assertIn("rollback", create_db.events)

                update_db = _FakeUsersPostgreSQLSession(self.store, fail_on_commit=err)
                with self.assertRaises(IntegrityError):
                    try:
                        update_user(
                            update_db,  # type: ignore[arg-type]
                            self.executive.id,
                            UserUpdateRequest(full_name="Changed Name"),
                        )
                    finally:
                        update_db.close()
                self.assertIn("rollback", update_db.events)

    def test_multi_role_require_roles_and_empty_roles_validation(self) -> None:
        with self.assertRaises(ValueError):
            require_roles()

        test_app = FastAPI()
        fake_db = _FakeUsersPostgreSQLSession(self.store)

        def _override_db():
            yield fake_db

        test_app.dependency_overrides[get_db] = _override_db

        @test_app.get("/managers-and-admins")
        def managers_only(
            user: User = Depends(require_roles(UserRole.ADMIN, UserRole.SALES_MANAGER)),
        ) -> dict[str, str]:
            return {"role": str(user.role)}

        async def _call_custom_app(token: str | None) -> int:
            raw_headers = (
                [(b"authorization", f"Bearer {token}".encode("latin-1"))]
                if token is not None
                else []
            )
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/managers-and-admins",
                "raw_path": b"/managers-and-admins",
                "query_string": b"",
                "headers": raw_headers,
                "client": ("127.0.0.1", 12345),
                "server": ("testserver", 80),
            }

            async def receive() -> dict[str, object]:
                return {"type": "http.request", "body": b"", "more_body": False}

            code = 500

            async def send(msg: dict[str, object]) -> None:
                nonlocal code
                if msg["type"] == "http.response.start":
                    code = int(msg["status"])

            await test_app(scope, receive, send)
            return code

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            self.assertEqual(
                asyncio.run(_call_custom_app(None)),
                status.HTTP_401_UNAUTHORIZED,
            )
            self.assertEqual(
                asyncio.run(_call_custom_app(self._token_for(self.admin, self.admin_session))),
                status.HTTP_200_OK,
            )
            self.assertEqual(
                asyncio.run(_call_custom_app(self._token_for(self.manager, self.manager_session))),
                status.HTTP_200_OK,
            )
            self.assertEqual(
                asyncio.run(_call_custom_app(self._token_for(self.executive, self.executive_session))),
                status.HTTP_403_FORBIDDEN,
            )

    def test_strict_bool_and_invalid_uuid_path_parameters_return_422(self) -> None:
        admin_token = self._token_for(self.admin, self.admin_session)

        for bad_bool in ("false", "true", 0, 1):
            with self.subTest(bad_bool=repr(bad_bool)):
                st, _, _, _ = self._request(
                    "PATCH",
                    f"/api/v1/users/{self.executive.id}/status",
                    token=admin_token,
                    json_body={"is_active": bad_bool},
                )
                self.assertEqual(st, status.HTTP_422_UNPROCESSABLE_CONTENT)

        for method, path, payload in (
            ("GET", "/api/v1/users/not-a-uuid", None),
            ("PATCH", "/api/v1/users/not-a-uuid", {"full_name": "Name"}),
            ("PATCH", "/api/v1/users/not-a-uuid/status", {"is_active": False}),
        ):
            with self.subTest(method=method, path=path):
                st, _, _, _ = self._request(
                    method,
                    path,
                    token=admin_token,
                    json_body=payload,
                )
                self.assertEqual(st, status.HTTP_422_UNPROCESSABLE_CONTENT)


if __name__ == "__main__":
    unittest.main()
