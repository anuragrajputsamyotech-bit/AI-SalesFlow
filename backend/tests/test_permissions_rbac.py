import asyncio
import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import Depends, FastAPI, status
from sqlalchemy.dialects import postgresql

from app.core.config import settings
from app.core.permissions import (
    AccessContext,
    AccessScope,
    Permission,
    resolve_access_context,
    resolve_role_permissions,
)
from app.core.security import create_access_token
from app.db.database import get_db
from app.modules.auth.dependencies import (
    get_current_user,
    require_any_permission,
    require_permissions,
    require_roles,
)
from app.modules.auth.models import UserSession
from app.modules.users.models import User, UserRole

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class _FakeResult:
    def __init__(self, user: User | None) -> None:
        self._user = user

    def scalar_one_or_none(self) -> User | None:
        return self._user


class _FakeAuthDBSession:
    def __init__(self, users: list[User], sessions: list[UserSession]) -> None:
        self.users = users
        self.sessions = sessions
        self.auth_query_count = 0

    def execute(self, statement: object) -> _FakeResult:
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)

        if "JOIN user_sessions ON user_sessions.user_id = users.id" in sql:
            self.auth_query_count += 1
            user_id = params["id_1"]
            session_id = params["id_2"]
            session_user_id = params["user_id_1"]
            now = params["expires_at_1"]
            for user in self.users:
                if user.id != user_id or not user.is_active:
                    continue
                for session in self.sessions:
                    if (
                        session.id == session_id
                        and session.user_id == user.id
                        and session.user_id == session_user_id
                        and session.revoked_at is None
                        and session.expires_at > now
                    ):
                        return _FakeResult(user)
            return _FakeResult(None)

        raise AssertionError(f"Unexpected SQL statement: {sql}")


async def _call_asgi(
    app: FastAPI,
    path: str,
    *,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in (headers or {}).items()
    ]
    scope: dict[str, object] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    status_code = 500
    response_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def send(msg: dict[str, object]) -> None:
        nonlocal status_code, response_headers
        if msg["type"] == "http.response.start":
            status_code = int(msg["status"])
            response_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in msg.get("headers", [])
            }
        elif msg["type"] == "http.response.body":
            chunks.append(bytes(msg.get("body", b"")))

    await app(scope, receive, send)
    raw = b"".join(chunks)
    return status_code, response_headers, json.loads(raw.decode("utf-8")) if raw else {}


class PermissionModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.admin = self._user(UserRole.ADMIN, "admin@aisalesflow.local")
        self.manager = self._user(UserRole.SALES_MANAGER, "manager@aisalesflow.local")
        self.exec_user = self._user(UserRole.SALES_EXECUTIVE, "exec@aisalesflow.local")

    def _user(self, role: UserRole, email: str) -> User:
        return User(
            id=uuid.uuid4(),
            full_name=f"Test {role}",
            email=email,
            password_hash="not-used",
            role=role,
            is_active=True,
        )

    def test_scope_enum_and_access_context_ranking(self) -> None:
        ctx = AccessContext(
            user=self.exec_user,
            permissions={
                Permission.LEADS_READ: AccessScope.OWN,
                Permission.COMPANIES_READ: AccessScope.TEAM,
                Permission.CONTACTS_READ: AccessScope.ALL,
            },
        )
        self.assertEqual(
            ctx.permission_codes,
            frozenset(
                {
                    Permission.LEADS_READ,
                    Permission.COMPANIES_READ,
                    Permission.CONTACTS_READ,
                }
            ),
        )
        self.assertEqual(ctx.get_scope(Permission.LEADS_READ), AccessScope.OWN)
        self.assertIsNone(ctx.get_scope(Permission.LEADS_ASSIGN))

        # Scope hierarchy: ALL >= TEAM >= OWN
        self.assertTrue(ctx.has_permission(Permission.LEADS_READ))
        self.assertTrue(ctx.has_permission(Permission.LEADS_READ, AccessScope.OWN))
        self.assertFalse(ctx.has_permission(Permission.LEADS_READ, AccessScope.TEAM))
        self.assertFalse(ctx.has_permission(Permission.LEADS_READ, AccessScope.ALL))

        self.assertTrue(ctx.has_permission(Permission.COMPANIES_READ, AccessScope.OWN))
        self.assertTrue(ctx.has_permission(Permission.COMPANIES_READ, AccessScope.TEAM))
        self.assertFalse(ctx.has_permission(Permission.COMPANIES_READ, AccessScope.ALL))

        self.assertTrue(ctx.has_permission(Permission.CONTACTS_READ, AccessScope.OWN))
        self.assertTrue(ctx.has_permission(Permission.CONTACTS_READ, AccessScope.TEAM))
        self.assertTrue(ctx.has_permission(Permission.CONTACTS_READ, AccessScope.ALL))

        with self.assertRaises(TypeError):
            ctx.permissions[Permission.LEADS_ASSIGN] = AccessScope.ALL  # type: ignore[index]

    def test_baseline_role_permission_and_scope_resolution(self) -> None:
        admin_ctx = resolve_access_context(self.admin)
        for perm in Permission:
            self.assertTrue(admin_ctx.has_permission(perm, AccessScope.ALL))

        manager_ctx = resolve_access_context(self.manager)
        self.assertFalse(manager_ctx.has_permission(Permission.USERS_READ))
        self.assertFalse(manager_ctx.has_permission(Permission.USERS_CREATE))
        self.assertTrue(manager_ctx.has_permission(Permission.COMPANIES_ARCHIVE, AccessScope.ALL))
        self.assertTrue(manager_ctx.has_permission(Permission.CONTACTS_ARCHIVE, AccessScope.ALL))
        self.assertTrue(manager_ctx.has_permission(Permission.LEADS_READ, AccessScope.ALL))
        self.assertTrue(manager_ctx.has_permission(Permission.LEADS_ASSIGN, AccessScope.ALL))
        self.assertTrue(manager_ctx.has_permission(Permission.LEADS_ARCHIVE, AccessScope.ALL))
        self.assertTrue(
            manager_ctx.has_permission(Permission.LEAD_ACTIVITIES_CREATE, AccessScope.ALL)
        )

        exec_ctx = resolve_access_context(self.exec_user)
        self.assertFalse(exec_ctx.has_permission(Permission.USERS_READ))
        self.assertFalse(exec_ctx.has_permission(Permission.COMPANIES_ARCHIVE))
        self.assertFalse(exec_ctx.has_permission(Permission.CONTACTS_ARCHIVE))
        self.assertFalse(exec_ctx.has_permission(Permission.LEADS_ASSIGN))
        self.assertFalse(exec_ctx.has_permission(Permission.LEADS_ARCHIVE))
        for own_perm in (
            Permission.COMPANIES_READ,
            Permission.COMPANIES_CREATE,
            Permission.COMPANIES_UPDATE,
            Permission.CONTACTS_READ,
            Permission.CONTACTS_CREATE,
            Permission.CONTACTS_UPDATE,
            Permission.LEADS_READ,
            Permission.LEADS_CREATE,
            Permission.LEADS_UPDATE,
            Permission.LEADS_TRANSITION_STATUS,
            Permission.LEAD_ACTIVITIES_READ,
            Permission.LEAD_ACTIVITIES_CREATE,
        ):
            self.assertEqual(exec_ctx.get_scope(own_perm), AccessScope.OWN)
            self.assertFalse(exec_ctx.has_permission(own_perm, AccessScope.ALL))

        with self.assertRaises(TypeError):
            resolve_role_permissions(UserRole.SALES_EXECUTIVE)[Permission.LEADS_ASSIGN] = AccessScope.ALL  # type: ignore[index]


class PermissionDependencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.admin = self._user(UserRole.ADMIN, "admin@aisalesflow.local")
        self.manager = self._user(UserRole.SALES_MANAGER, "manager@aisalesflow.local")
        self.exec_user = self._user(UserRole.SALES_EXECUTIVE, "exec@aisalesflow.local")

        self.admin_session = self._session(self.admin.id)
        self.manager_session = self._session(self.manager.id)
        self.exec_session = self._session(self.exec_user.id)

        self.users = [self.admin, self.manager, self.exec_user]
        self.sessions = [self.admin_session, self.manager_session, self.exec_session]

    def _user(self, role: UserRole, email: str) -> User:
        return User(
            id=uuid.uuid4(),
            full_name=f"User {role}",
            email=email,
            password_hash="not-used",
            role=role,
            is_active=True,
        )

    def _session(self, user_id: uuid.UUID, *, revoked: bool = False) -> UserSession:
        return UserSession(
            id=uuid.uuid4(),
            user_id=user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="a" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=self.now - timedelta(seconds=10) if revoked else None,
        )

    def _token(self, user: User, session: UserSession) -> str:
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return create_access_token(user.id, session.id)

    def _build_app(self, fake_db: _FakeAuthDBSession) -> FastAPI:
        app = FastAPI()

        def _override_db():
            yield fake_db

        app.dependency_overrides[get_db] = _override_db

        @app.get("/users-manage")
        def users_manage(
            ctx: AccessContext = Depends(require_permissions(Permission.USERS_READ)),
        ) -> dict[str, str]:
            return {"scope": str(ctx.get_scope(Permission.USERS_READ))}

        @app.get("/leads-read")
        def leads_read(
            current_user: User = Depends(get_current_user),
            ctx: AccessContext = Depends(require_permissions(Permission.LEADS_READ)),
        ) -> dict[str, str]:
            return {
                "user_id": str(current_user.id),
                "scope": str(ctx.get_scope(Permission.LEADS_READ)),
            }

        @app.get("/leads-read-all")
        def leads_read_all(
            ctx: AccessContext = Depends(
                require_permissions(
                    Permission.LEADS_READ,
                    minimum_scope=AccessScope.ALL,
                )
            ),
        ) -> dict[str, str]:
            return {"scope": str(ctx.get_scope(Permission.LEADS_READ))}

        @app.get("/leads-assign-and-read")
        def leads_assign_and_read(
            ctx: AccessContext = Depends(
                require_permissions(Permission.LEADS_READ, Permission.LEADS_ASSIGN)
            ),
        ) -> dict[str, str]:
            return {"ok": "true"}

        @app.get("/leads-any")
        def leads_any(
            ctx: AccessContext = Depends(
                require_any_permission(Permission.LEADS_ASSIGN, Permission.LEADS_READ)
            ),
        ) -> dict[str, str]:
            return {"scope": str(ctx.get_scope(Permission.LEADS_READ))}

        @app.get("/legacy-admin-role")
        def legacy_admin(
            user: User = Depends(require_roles(UserRole.ADMIN)),
        ) -> dict[str, str]:
            return {"role": str(user.role)}

        return app

    def _call(
        self,
        path: str,
        token: str | None = None,
    ) -> tuple[int, dict[str, str], dict[str, object], _FakeAuthDBSession]:
        fake_db = _FakeAuthDBSession(self.users, self.sessions)
        app = self._build_app(fake_db)
        headers = {"Authorization": f"Bearer {token}"} if token is not None else None
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            st, resp_headers, body = asyncio.run(
                _call_asgi(app, path, headers=headers)
            )
        return st, resp_headers, body, fake_db

    def test_unauthenticated_and_invalid_tokens_return_401(self) -> None:
        revoked_session = self._session(self.admin.id, revoked=True)
        self.sessions.append(revoked_session)
        revoked_token = self._token(self.admin, revoked_session)

        for path in ("/leads-read", "/leads-any", "/users-manage"):
            for bad_token in (None, "invalid-jwt", revoked_token):
                with self.subTest(path=path, has_token=bad_token is not None):
                    st, hdrs, _, _ = self._call(path, token=bad_token)
                    self.assertEqual(st, status.HTTP_401_UNAUTHORIZED)
                    self.assertEqual(hdrs.get("www-authenticate"), "Bearer")

    def test_admin_manager_and_executive_permission_and_scope_enforcement(self) -> None:
        admin_tok = self._token(self.admin, self.admin_session)
        mgr_tok = self._token(self.manager, self.manager_session)
        exec_tok = self._token(self.exec_user, self.exec_session)

        # Admin has full access across all endpoints including legacy require_roles
        for path in (
            "/users-manage",
            "/leads-read",
            "/leads-read-all",
            "/leads-assign-and-read",
            "/leads-any",
            "/legacy-admin-role",
        ):
            st, _, _, db = self._call(path, token=admin_tok)
            self.assertEqual(st, status.HTTP_200_OK)
            self.assertEqual(db.auth_query_count, 1)

        # Sales Manager passes CRM permissions & ALL scope, gets 403 on users-manage & legacy admin
        for ok_path in ("/leads-read", "/leads-read-all", "/leads-assign-and-read", "/leads-any"):
            st, _, _, _ = self._call(ok_path, token=mgr_tok)
            self.assertEqual(st, status.HTTP_200_OK)
        for denied_path in ("/users-manage", "/legacy-admin-role"):
            st, _, body, _ = self._call(denied_path, token=mgr_tok)
            self.assertEqual(st, status.HTTP_403_FORBIDDEN)
            self.assertEqual(body, {"detail": "Insufficient permissions."})

        # Sales Executive passes OWN leads-read & leads-any, denied on ALL scope, assign, users
        st_own, _, body_own, db_own = self._call("/leads-read", token=exec_tok)
        self.assertEqual(st_own, status.HTTP_200_OK)
        self.assertEqual(body_own["scope"], "own")
        self.assertEqual(db_own.auth_query_count, 1)

        st_any, _, _, _ = self._call("/leads-any", token=exec_tok)
        self.assertEqual(st_any, status.HTTP_200_OK)

        for denied_path in (
            "/leads-read-all",
            "/leads-assign-and-read",
            "/users-manage",
            "/legacy-admin-role",
        ):
            st, _, body, _ = self._call(denied_path, token=exec_tok)
            self.assertEqual(st, status.HTTP_403_FORBIDDEN)
            self.assertEqual(body, {"detail": "Insufficient permissions."})

    def test_dynamic_custom_permission_resolution_compatibility(self) -> None:
        exec_tok = self._token(self.exec_user, self.exec_session)

        # Simulate Option B granting LEADS_READ with TEAM scope and LEADS_ASSIGN dynamically
        custom_ctx = AccessContext(
            user=self.exec_user,
            permissions={
                Permission.LEADS_READ: AccessScope.TEAM,
                Permission.LEADS_ASSIGN: AccessScope.OWN,
            },
        )
        with patch(
            "app.modules.auth.dependencies.resolve_access_context",
            return_value=custom_ctx,
        ):
            st_ok, _, _, _ = self._call("/leads-assign-and-read", token=exec_tok)
            self.assertEqual(st_ok, status.HTTP_200_OK)
            st_all, _, _, _ = self._call("/leads-read-all", token=exec_tok)
            self.assertEqual(st_all, status.HTTP_403_FORBIDDEN)

    def test_invalid_dependency_arguments_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            require_permissions()
        with self.assertRaises(ValueError):
            require_any_permission()
        with self.assertRaises(ValueError):
            require_permissions("not:a:permission")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            require_permissions(Permission.LEADS_READ, minimum_scope="global")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
