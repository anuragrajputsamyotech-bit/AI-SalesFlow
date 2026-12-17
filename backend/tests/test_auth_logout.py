import asyncio
import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql.dml import Update
from sqlalchemy.sql.selectable import Select

from app.core.config import settings
from app.core.security import create_access_token
from app.db.database import get_db
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import UserSession
from app.modules.auth.service import logout_user_session
from app.modules.users.models import User, UserRole

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class _FakeExecuteResult:
    def __init__(self, scalar_value: object = None) -> None:
        self._scalar = scalar_value

    def scalar_one_or_none(self) -> object:
        return self._scalar


class _FakeLogoutSession:
    """In-memory PostgreSQL Session double supporting Select join + transactional Update."""

    def __init__(
        self,
        users: list[User],
        sessions: list[UserSession],
        *,
        fail_on_execute_update: Exception | None = None,
        fail_on_commit: Exception | None = None,
        events: list[str] | None = None,
    ) -> None:
        self.users = users
        self.sessions = sessions
        self.fail_on_execute_update = fail_on_execute_update
        self.fail_on_commit = fail_on_commit
        self.events = events if events is not None else []
        self._pending_revocations: list[tuple[uuid.UUID, uuid.UUID, datetime, str]] = []

    def execute(self, statement: object) -> _FakeExecuteResult:
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)

        if isinstance(statement, Select):
            assert "JOIN user_sessions ON user_sessions.user_id = users.id" in sql
            assert "users.is_active IS true" in sql
            assert "user_sessions.revoked_at IS NULL" in sql
            assert "user_sessions.expires_at >" in sql

            user_id = params["id_1"]
            session_id = params["id_2"]
            session_user_id = params["user_id_1"]
            query_now = params["expires_at_1"]

            matched_user: User | None = None
            for user in self.users:
                if user.id != user_id or not user.is_active:
                    continue
                for session in self.sessions:
                    if (
                        session.id == session_id
                        and session.user_id == user.id
                        and session.user_id == session_user_id
                        and session.revoked_at is None
                        and session.expires_at > query_now
                    ):
                        matched_user = user
                        break
                if matched_user is not None:
                    break
            return _FakeExecuteResult(matched_user)

        if isinstance(statement, Update):
            self.events.append("execute_update")
            assert "UPDATE user_sessions" in sql
            assert "user_sessions.id =" in sql
            assert "user_sessions.user_id =" in sql
            assert "user_sessions.revoked_at IS NULL" in sql

            if self.fail_on_execute_update is not None:
                raise self.fail_on_execute_update

            session_id = params["id_1"]
            user_id = params["user_id_1"]
            revoked_at = params["revoked_at"]
            revoked_reason = params["revoked_reason"]
            self._pending_revocations.append(
                (session_id, user_id, revoked_at, revoked_reason)
            )
            return _FakeExecuteResult(None)

        raise AssertionError(f"Unexpected statement: {sql}")

    def commit(self) -> None:
        self.events.append("commit")
        if self.fail_on_commit is not None:
            raise self.fail_on_commit
        for session_id, user_id, revoked_at, revoked_reason in self._pending_revocations:
            for session in self.sessions:
                if (
                    session.id == session_id
                    and session.user_id == user_id
                    and session.revoked_at is None
                ):
                    session.revoked_at = revoked_at
                    session.revoked_reason = revoked_reason
        self._pending_revocations.clear()

    def rollback(self) -> None:
        self.events.append("rollback")
        self._pending_revocations.clear()


async def _call_logout_asgi(
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    scope: dict[str, object] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/auth/logout",
        "raw_path": b"/api/v1/auth/logout",
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    sent_request = False

    async def receive() -> dict[str, object]:
        nonlocal sent_request
        if not sent_request:
            sent_request = True
            return {"type": "http.request", "body": b"", "more_body": False}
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
    return response_status, response_headers, b"".join(body_chunks)


class AuthLogoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.user_id = uuid.uuid4()
        self.other_user_id = uuid.uuid4()
        self.current_session_id = uuid.uuid4()
        self.second_device_session_id = uuid.uuid4()
        self.other_user_session_id = uuid.uuid4()

        self.user = User(
            id=self.user_id,
            full_name="Sales Exec",
            email="exec@aisalesflow.local",
            password_hash="not-used",
            role=UserRole.SALES_EXECUTIVE,
            is_active=True,
        )
        self.other_user = User(
            id=self.other_user_id,
            full_name="Other Exec",
            email="other@aisalesflow.local",
            password_hash="not-used",
            role=UserRole.SALES_MANAGER,
            is_active=True,
        )

        self.current_session = UserSession(
            id=self.current_session_id,
            user_id=self.user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="a" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )
        self.second_device_session = UserSession(
            id=self.second_device_session_id,
            user_id=self.user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="b" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )
        self.other_user_session = UserSession(
            id=self.other_user_session_id,
            user_id=self.other_user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="c" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )

        self.addCleanup(app.dependency_overrides.clear)

    def _override_db(self, fake_db: _FakeLogoutSession) -> None:
        def _dep():
            yield fake_db

        app.dependency_overrides[get_db] = _dep

    def _make_access_token(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> str:
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return create_access_token(user_id, session_id)

    def _post_logout(
        self,
        fake_db: _FakeLogoutSession,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        self._override_db(fake_db)
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return asyncio.run(_call_logout_asgi(headers=headers))

    def test_successful_logout_revokes_only_current_session_and_returns_204(
        self,
    ) -> None:
        fake_db = _FakeLogoutSession(
            [self.user, self.other_user],
            [
                self.current_session,
                self.second_device_session,
                self.other_user_session,
            ],
        )
        token = self._make_access_token(self.user_id, self.current_session_id)

        status_code, _, body = self._post_logout(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(body, b"")

        self.assertIsNotNone(self.current_session.revoked_at)
        self.assertEqual(self.current_session.revoked_at.tzinfo, timezone.utc)
        self.assertEqual(self.current_session.revoked_reason, "logout")

        # Other sessions belonging to the same user or other users remain active
        self.assertIsNone(self.second_device_session.revoked_at)
        self.assertIsNone(self.second_device_session.revoked_reason)
        self.assertIsNone(self.other_user_session.revoked_at)
        self.assertIsNone(self.other_user_session.revoked_reason)

    def test_missing_access_token_returns_401(self) -> None:
        fake_db = _FakeLogoutSession([self.user], [self.current_session])

        for headers in (None, {"Authorization": "Bearer   "}, {"Authorization": "Basic abc"}):
            with self.subTest(headers=headers):
                status_code, resp_headers, _ = self._post_logout(fake_db, headers=headers)
                self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
                self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")

        self.assertIsNone(self.current_session.revoked_at)

    def test_invalid_access_token_returns_401(self) -> None:
        fake_db = _FakeLogoutSession([self.user], [self.current_session])
        valid_token = self._make_access_token(self.user_id, self.current_session_id)
        tampered_token = f"{valid_token[:-2]}xx"

        for bad_token in ("not-a-jwt", tampered_token):
            with self.subTest(bad_token=bad_token):
                status_code, resp_headers, _ = self._post_logout(
                    fake_db,
                    headers={"Authorization": f"Bearer {bad_token}"},
                )
                self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
                self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")

        self.assertIsNone(self.current_session.revoked_at)

    def test_already_revoked_session_rejected_at_endpoint_and_safe_in_service(
        self,
    ) -> None:
        prior_revoked_at = self.now - timedelta(minutes=5)
        self.current_session.revoked_at = prior_revoked_at
        self.current_session.revoked_reason = "rotated"
        fake_db = _FakeLogoutSession([self.user], [self.current_session])
        token = self._make_access_token(self.user_id, self.current_session_id)

        status_code, resp_headers, _ = self._post_logout(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")
        self.assertEqual(self.current_session.revoked_at, prior_revoked_at)
        self.assertEqual(self.current_session.revoked_reason, "rotated")

        # Direct service call is also idempotent and preserves prior revocation metadata
        logout_user_session(
            db=fake_db,  # type: ignore[arg-type]
            user_id=self.user_id,
            session_id=self.current_session_id,
        )
        self.assertEqual(self.current_session.revoked_at, prior_revoked_at)
        self.assertEqual(self.current_session.revoked_reason, "rotated")

    def test_session_belonging_to_another_user_is_rejected_and_not_revoked(
        self,
    ) -> None:
        fake_db = _FakeLogoutSession(
            [self.user, self.other_user],
            [self.current_session, self.other_user_session],
        )
        mismatched_token = self._make_access_token(
            self.user_id,
            self.other_user_session_id,
        )

        status_code, resp_headers, _ = self._post_logout(
            fake_db,
            headers={"Authorization": f"Bearer {mismatched_token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")
        self.assertIsNone(self.other_user_session.revoked_at)

        # Direct service call scoped by user_id also cannot revoke another user's session
        logout_user_session(
            db=fake_db,  # type: ignore[arg-type]
            user_id=self.user_id,
            session_id=self.other_user_session_id,
        )
        self.assertIsNone(self.other_user_session.revoked_at)

    def test_database_failure_triggers_rollback_and_keeps_session_active(self) -> None:
        exec_fail_events: list[str] = []
        exec_fail_db = _FakeLogoutSession(
            [self.user],
            [self.current_session],
            fail_on_execute_update=SQLAlchemyError("update failed"),
            events=exec_fail_events,
        )
        with self.assertRaises(SQLAlchemyError):
            logout_user_session(
                db=exec_fail_db,  # type: ignore[arg-type]
                user_id=self.user_id,
                session_id=self.current_session_id,
            )
        self.assertEqual(exec_fail_events, ["execute_update", "rollback"])
        self.assertIsNone(self.current_session.revoked_at)

        commit_fail_events: list[str] = []
        commit_fail_db = _FakeLogoutSession(
            [self.user],
            [self.current_session],
            fail_on_commit=SQLAlchemyError("commit failed"),
            events=commit_fail_events,
        )
        with self.assertRaises(SQLAlchemyError):
            logout_user_session(
                db=commit_fail_db,  # type: ignore[arg-type]
                user_id=self.user_id,
                session_id=self.current_session_id,
            )
        self.assertEqual(commit_fail_events, ["execute_update", "commit", "rollback"])
        self.assertIsNone(self.current_session.revoked_at)
        self.assertIsNone(self.current_session.revoked_reason)

    def test_old_access_token_is_rejected_after_logout(self) -> None:
        fake_db = _FakeLogoutSession(
            [self.user],
            [self.current_session, self.second_device_session],
        )
        logged_out_token = self._make_access_token(
            self.user_id,
            self.current_session_id,
        )
        second_device_token = self._make_access_token(
            self.user_id,
            self.second_device_session_id,
        )

        # Logout current session
        status_code, _, _ = self._post_logout(
            fake_db,
            headers={"Authorization": f"Bearer {logged_out_token}"},
        )
        self.assertEqual(status_code, status.HTTP_204_NO_CONTENT)

        # get_current_user rejects the logged-out access token
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            with self.assertRaises(Exception) as exc_ctx:
                get_current_user(
                    credentials=HTTPAuthorizationCredentials(
                        scheme="Bearer",
                        credentials=logged_out_token,
                    ),
                    db=fake_db,  # type: ignore[arg-type]
                )
            self.assertEqual(getattr(exc_ctx.exception, "status_code", None), 401)

            # Second device session's token remains accepted
            active_user = get_current_user(
                credentials=HTTPAuthorizationCredentials(
                    scheme="Bearer",
                    credentials=second_device_token,
                ),
                db=fake_db,  # type: ignore[arg-type]
            )
            self.assertIs(active_user, self.user)

        # Repeated logout with the logged-out token returns 401 via get_current_user
        repeat_status, _, _ = self._post_logout(
            fake_db,
            headers={"Authorization": f"Bearer {logged_out_token}"},
        )
        self.assertEqual(repeat_status, status.HTTP_401_UNAUTHORIZED)

    def test_logout_route_registered_in_openapi_with_204(self) -> None:
        self.assertEqual(app.url_path_for("logout"), "/api/v1/auth/logout")
        openapi_schema = app.openapi()
        self.assertIn("/api/v1/auth/logout", openapi_schema["paths"])
        logout_op = openapi_schema["paths"]["/api/v1/auth/logout"]["post"]
        self.assertIn("204", logout_op["responses"])
        self.assertIn("security", logout_op)


if __name__ == "__main__":
    unittest.main()
