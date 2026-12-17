import asyncio
import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
from fastapi import status
from sqlalchemy.dialects import postgresql

from app.core.config import settings
from app.core.security import create_access_token
from app.db.database import get_db
from app.main import app
from app.modules.auth.models import UserSession
from app.modules.users.models import User, UserRole

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class _FakeExecuteResult:
    def __init__(self, user: User | None) -> None:
        self._user = user

    def scalar_one_or_none(self) -> User | None:
        return self._user


class _FakeMeSession:
    """In-memory PostgreSQL Session double counting DB queries for /auth/me."""

    def __init__(self, users: list[User], sessions: list[UserSession]) -> None:
        self.users = users
        self.sessions = sessions
        self.query_count = 0

    def execute(self, statement: object) -> _FakeExecuteResult:
        self.query_count += 1
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)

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


async def _call_me_asgi(
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    scope: dict[str, object] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/v1/auth/me",
        "raw_path": b"/api/v1/auth/me",
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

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


class AuthMeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.addCleanup(app.dependency_overrides.clear)

    def _create_user_and_session(
        self,
        *,
        role: UserRole,
        full_name: str,
        email: str,
        is_active: bool = True,
        revoked_at: datetime | None = None,
    ) -> tuple[User, UserSession]:
        user = User(
            id=uuid.uuid4(),
            full_name=full_name,
            email=email,
            password_hash="$argon2id$sensitive-hash-value",
            role=role,
            is_active=is_active,
            created_at=self.now,
            updated_at=self.now,
        )
        session = UserSession(
            id=uuid.uuid4(),
            user_id=user.id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="a" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=revoked_at,
        )
        return user, session

    def _get_me(
        self,
        fake_db: _FakeMeSession,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], dict[str, object]]:
        def _dep():
            yield fake_db

        app.dependency_overrides[get_db] = _dep
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return asyncio.run(_call_me_asgi(headers=headers))

    def _make_access_token(self, user_id: uuid.UUID, session_id: uuid.UUID) -> str:
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return create_access_token(user_id, session_id)

    def test_role_profiles_return_public_user_without_sensitive_fields_or_extra_queries(
        self,
    ) -> None:
        roles = [
            (UserRole.ADMIN, "Admin User", "admin@aisalesflow.local", "admin"),
            (
                UserRole.SALES_MANAGER,
                "Manager User",
                "manager@aisalesflow.local",
                "sales_manager",
            ),
            (
                UserRole.SALES_EXECUTIVE,
                "Executive User",
                "exec@aisalesflow.local",
                "sales_executive",
            ),
        ]

        for role, full_name, email, expected_role in roles:
            with self.subTest(role=expected_role):
                user, session = self._create_user_and_session(
                    role=role,
                    full_name=full_name,
                    email=email,
                )
                fake_db = _FakeMeSession([user], [session])
                token = self._make_access_token(user.id, session.id)

                status_code, _, body = self._get_me(
                    fake_db,
                    headers={"Authorization": f"Bearer {token}"},
                )

                self.assertEqual(status_code, status.HTTP_200_OK)
                self.assertEqual(fake_db.query_count, 1)
                self.assertEqual(
                    body,
                    {
                        "id": str(user.id),
                        "full_name": full_name,
                        "email": email,
                        "role": expected_role,
                    },
                )
                serialized = json.dumps(body)
                self.assertNotIn("password_hash", serialized)
                self.assertNotIn("sensitive-hash-value", serialized)
                self.assertNotIn("refresh_token_hash", serialized)
                self.assertNotIn("token_family_id", serialized)
                self.assertNotIn("is_active", body)

    def test_missing_or_invalid_token_returns_401(self) -> None:
        user, session = self._create_user_and_session(
            role=UserRole.SALES_EXECUTIVE,
            full_name="Executive User",
            email="exec@aisalesflow.local",
        )
        fake_db = _FakeMeSession([user], [session])
        valid_token = self._make_access_token(user.id, session.id)
        tampered_token = f"{valid_token[:-2]}zz"

        for headers in (
            None,
            {"Authorization": "Basic abc"},
            {"Authorization": "Bearer   "},
            {"Authorization": "Bearer not-a-jwt"},
            {"Authorization": f"Bearer {tampered_token}"},
        ):
            with self.subTest(headers=headers):
                status_code, resp_headers, _ = self._get_me(fake_db, headers=headers)
                self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
                self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")

    def test_expired_token_returns_401(self) -> None:
        user, session = self._create_user_and_session(
            role=UserRole.SALES_EXECUTIVE,
            full_name="Executive User",
            email="exec@aisalesflow.local",
        )
        fake_db = _FakeMeSession([user], [session])
        past = self.now - timedelta(minutes=20)
        expired_token = jwt.encode(
            {
                "sub": str(user.id),
                "sid": str(session.id),
                "jti": str(uuid.uuid4()),
                "iat": past,
                "exp": past + timedelta(minutes=15),
                "type": "access",
            },
            TEST_SECRET_KEY,
            algorithm="HS256",
        )

        status_code, resp_headers, _ = self._get_me(
            fake_db,
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")

    def test_revoked_session_returns_401(self) -> None:
        user, session = self._create_user_and_session(
            role=UserRole.SALES_MANAGER,
            full_name="Manager User",
            email="manager@aisalesflow.local",
            revoked_at=self.now - timedelta(seconds=30),
        )
        fake_db = _FakeMeSession([user], [session])
        token = self._make_access_token(user.id, session.id)

        status_code, resp_headers, _ = self._get_me(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")

    def test_inactive_user_returns_401(self) -> None:
        user, session = self._create_user_and_session(
            role=UserRole.ADMIN,
            full_name="Inactive Admin",
            email="inactive@aisalesflow.local",
            is_active=False,
        )
        fake_db = _FakeMeSession([user], [session])
        token = self._make_access_token(user.id, session.id)

        status_code, resp_headers, _ = self._get_me(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp_headers.get("www-authenticate"), "Bearer")

    def test_me_route_registered_in_openapi(self) -> None:
        self.assertEqual(app.url_path_for("read_current_user"), "/api/v1/auth/me")
        openapi_schema = app.openapi()
        self.assertIn("/api/v1/auth/me", openapi_schema["paths"])
        me_op = openapi_schema["paths"]["/api/v1/auth/me"]["get"]
        self.assertIn("200", me_op["responses"])
        self.assertIn("security", me_op)


if __name__ == "__main__":
    unittest.main()
