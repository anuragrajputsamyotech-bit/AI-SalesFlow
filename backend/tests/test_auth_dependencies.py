import asyncio
import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.dialects import postgresql

from app.core.config import settings
from app.core.security import create_access_token
from app.db.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import UserSession
from app.modules.users.models import User, UserRole

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class _FakeExecuteResult:
    def __init__(self, user: User | None) -> None:
        self._user = user

    def scalar_one_or_none(self) -> User | None:
        return self._user


class _FakePostgreSQLSession:
    """In-memory Session double that compiles and evaluates the PostgreSQL Select."""

    def __init__(self, users: list[User], sessions: list[UserSession]) -> None:
        self.users = users
        self.sessions = sessions
        self.last_sql: str | None = None
        self.last_params: dict[str, object] = {}

    def execute(self, statement: object) -> _FakeExecuteResult:
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)
        self.last_sql = sql
        self.last_params = params

        assert "JOIN user_sessions ON user_sessions.user_id = users.id" in sql
        assert "users.is_active IS true" in sql
        assert "user_sessions.revoked_at IS NULL" in sql
        assert "user_sessions.expires_at >" in sql

        user_id = params["id_1"]
        session_id = params["id_2"]
        session_user_id = params["user_id_1"]
        query_now = params["expires_at_1"]
        assert isinstance(query_now, datetime)
        assert query_now.tzinfo == timezone.utc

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


def _build_test_app(fake_db: _FakePostgreSQLSession) -> FastAPI:
    app = FastAPI()

    def _override_get_db():
        yield fake_db

    app.dependency_overrides[get_db] = _override_get_db

    @app.get("/protected")
    def protected_route(current_user: User = Depends(get_current_user)) -> dict[str, str]:
        return {
            "id": str(current_user.id),
            "email": current_user.email,
            "role": str(current_user.role),
        }

    return app


async def _call_asgi(
    app: FastAPI,
    path: str = "/protected",
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    scope = {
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


class AuthDependencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.user_id = uuid.uuid4()
        self.other_user_id = uuid.uuid4()
        self.session_id = uuid.uuid4()
        self.other_session_id = uuid.uuid4()

        self.active_user = User(
            id=self.user_id,
            full_name="Test Sales Exec",
            email="exec@aisalesflow.local",
            password_hash="not-checked-here",
            role=UserRole.SALES_EXECUTIVE,
            is_active=True,
        )
        self.other_user = User(
            id=self.other_user_id,
            full_name="Other User",
            email="other@aisalesflow.local",
            password_hash="not-checked-here",
            role=UserRole.SALES_MANAGER,
            is_active=True,
        )
        self.active_session = UserSession(
            id=self.session_id,
            user_id=self.user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="a" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )
        self.other_user_session = UserSession(
            id=self.other_session_id,
            user_id=self.other_user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="b" * 64,
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )

    def _make_token(self, user_id: uuid.UUID, session_id: uuid.UUID) -> str:
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return create_access_token(user_id, session_id)

    def _request(
        self,
        fake_db: _FakePostgreSQLSession,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], dict[str, object]]:
        app = _build_test_app(fake_db)
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return asyncio.run(_call_asgi(app, headers=headers))

    def test_valid_token_active_user_and_valid_session_returns_user(self) -> None:
        token = self._make_token(self.user_id, self.session_id)
        fake_db = _FakePostgreSQLSession([self.active_user], [self.active_session])

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            resolved_user = get_current_user(
                credentials=HTTPAuthorizationCredentials(
                    scheme="Bearer",
                    credentials=token,
                ),
                db=fake_db,  # type: ignore[arg-type]
            )
        self.assertIs(resolved_user, self.active_user)

        status_code, _, body = self._request(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_200_OK)
        self.assertEqual(body["id"], str(self.user_id))
        self.assertEqual(body["email"], "exec@aisalesflow.local")

    def test_missing_or_malformed_bearer_credentials_return_401(self) -> None:
        fake_db = _FakePostgreSQLSession([self.active_user], [self.active_session])

        # Missing Authorization header through FastAPI route
        status_code, headers, _ = self._request(fake_db, headers=None)
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

        # Non-Bearer scheme through FastAPI route
        status_code, headers, _ = self._request(
            fake_db,
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

        # Blank Bearer token through FastAPI route
        status_code, headers, _ = self._request(
            fake_db,
            headers={"Authorization": "Bearer    "},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

        # Direct call with non-Bearer scheme
        with self.assertRaises(HTTPException) as exc_ctx:
            get_current_user(
                credentials=HTTPAuthorizationCredentials(
                    scheme="Basic",
                    credentials="abc",
                ),
                db=fake_db,  # type: ignore[arg-type]
            )
        self.assertEqual(exc_ctx.exception.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(exc_ctx.exception.headers, {"WWW-Authenticate": "Bearer"})

    def test_invalid_or_tampered_token_returns_401(self) -> None:
        fake_db = _FakePostgreSQLSession([self.active_user], [self.active_session])
        valid_token = self._make_token(self.user_id, self.session_id)
        tampered_token = f"{valid_token[:-2]}aa"

        for bad_token in (tampered_token, "not-a-jwt"):
            with self.subTest(bad_token=bad_token):
                status_code, headers, _ = self._request(
                    fake_db,
                    headers={"Authorization": f"Bearer {bad_token}"},
                )
                self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
                self.assertEqual(headers.get("www-authenticate"), "Bearer")

        # Wrong token type signed with the valid secret
        wrong_type_token = jwt.encode(
            {
                "sub": str(self.user_id),
                "sid": str(self.session_id),
                "jti": str(uuid.uuid4()),
                "iat": self.now,
                "exp": self.now + timedelta(minutes=15),
                "type": "refresh",
            },
            TEST_SECRET_KEY,
            algorithm="HS256",
        )
        status_code, headers, _ = self._request(
            fake_db,
            headers={"Authorization": f"Bearer {wrong_type_token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

    def test_inactive_user_returns_401(self) -> None:
        self.active_user.is_active = False
        token = self._make_token(self.user_id, self.session_id)
        fake_db = _FakePostgreSQLSession([self.active_user], [self.active_session])

        status_code, headers, _ = self._request(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

    def test_revoked_session_returns_401(self) -> None:
        self.active_session.revoked_at = self.now - timedelta(seconds=10)
        token = self._make_token(self.user_id, self.session_id)
        fake_db = _FakePostgreSQLSession([self.active_user], [self.active_session])

        status_code, headers, _ = self._request(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

    def test_expired_session_returns_401(self) -> None:
        self.active_session.expires_at = self.now - timedelta(seconds=1)
        token = self._make_token(self.user_id, self.session_id)
        fake_db = _FakePostgreSQLSession([self.active_user], [self.active_session])

        status_code, headers, _ = self._request(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

    def test_session_belonging_to_another_user_returns_401(self) -> None:
        # Token claims active_user's id as sub, but another user's active session as sid
        token = self._make_token(self.user_id, self.other_session_id)
        fake_db = _FakePostgreSQLSession(
            [self.active_user, self.other_user],
            [self.active_session, self.other_user_session],
        )

        status_code, headers, _ = self._request(
            fake_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

    def test_missing_user_or_missing_session_returns_401(self) -> None:
        token = self._make_token(self.user_id, self.session_id)

        # Missing user
        no_user_db = _FakePostgreSQLSession([], [self.active_session])
        status_code, headers, _ = self._request(
            no_user_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

        # Missing session
        no_session_db = _FakePostgreSQLSession([self.active_user], [])
        status_code, headers, _ = self._request(
            no_session_db,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

    def test_missing_or_invalid_jwt_config_is_not_masked_as_401(self) -> None:
        token = self._make_token(self.user_id, self.session_id)
        fake_db = _FakePostgreSQLSession([self.active_user], [self.active_session])

        for bad_secret in (None, "too-short-secret", "replace-me-with-real-secret"):
            with (
                self.subTest(bad_secret=bad_secret),
                patch.object(settings, "SECRET_KEY", bad_secret),
            ):
                with self.assertRaises(ValueError):
                    get_current_user(
                        credentials=HTTPAuthorizationCredentials(
                            scheme="Bearer",
                            credentials=token,
                        ),
                        db=fake_db,  # type: ignore[arg-type]
                    )

        with patch.object(settings, "ALGORITHM", "HS512"):
            with self.assertRaises(ValueError):
                get_current_user(
                    credentials=HTTPAuthorizationCredentials(
                        scheme="Bearer",
                        credentials=token,
                    ),
                    db=fake_db,  # type: ignore[arg-type]
                )


if __name__ == "__main__":
    unittest.main()
