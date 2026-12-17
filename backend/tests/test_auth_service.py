import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
)
from app.modules.auth.models import UserSession
from app.modules.auth.schemas import LoginRequest, TokenResponse
from app.modules.auth.service import InvalidCredentialsError, login_user
from app.modules.users.models import User, UserRole

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class _FakeExecuteResult:
    def __init__(self, user: User | None) -> None:
        self._user = user

    def scalar_one_or_none(self) -> User | None:
        return self._user


class _FakeAuthServiceSession:
    """In-memory SQLAlchemy Session double tracking transaction lifecycle."""

    def __init__(
        self,
        users: list[User],
        *,
        fail_on_flush: Exception | None = None,
        fail_on_commit: Exception | None = None,
        events: list[str] | None = None,
    ) -> None:
        self.users = users
        self.fail_on_flush = fail_on_flush
        self.fail_on_commit = fail_on_commit
        self.events: list[str] = events if events is not None else []
        self.pending: list[UserSession] = []
        self.committed: list[UserSession] = []
        self.rolled_back_count = 0

    def execute(self, statement: object) -> _FakeExecuteResult:
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)
        assert "FROM users" in sql
        assert "users.email =" in sql
        lookup_email = params["email_1"]
        matched = next((u for u in self.users if u.email == lookup_email), None)
        return _FakeExecuteResult(matched)

    def add(self, instance: UserSession) -> None:
        self.events.append("add")
        self.pending.append(instance)

    def flush(self) -> None:
        self.events.append("flush")
        if self.fail_on_flush is not None:
            raise self.fail_on_flush
        for item in self.pending:
            if item.id is None:
                item.id = uuid.uuid4()

    def commit(self) -> None:
        self.events.append("commit")
        if self.fail_on_commit is not None:
            raise self.fail_on_commit
        self.committed.extend(self.pending)
        self.pending.clear()

    def rollback(self) -> None:
        self.events.append("rollback")
        self.rolled_back_count += 1
        self.pending.clear()


class AuthLoginServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw_password = "StrongSalesPassword!2026"
        cls.password_hash = hash_password(cls.raw_password)

    def setUp(self) -> None:
        self.user_id = uuid.uuid4()
        self.active_user = User(
            id=self.user_id,
            full_name="Sales Executive",
            email="sales.exec@aisalesflow.local",
            password_hash=self.password_hash,
            role=UserRole.SALES_EXECUTIVE,
            is_active=True,
        )
        self.inactive_user = User(
            id=uuid.uuid4(),
            full_name="Disabled User",
            email="disabled@aisalesflow.local",
            password_hash=self.password_hash,
            role=UserRole.SALES_EXECUTIVE,
            is_active=False,
        )

    def _login(
        self,
        db: _FakeAuthServiceSession,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, TokenResponse]:
        login_data = LoginRequest(email=email, password=password)
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return login_user(
                db=db,  # type: ignore[arg-type]
                login_data=login_data,
                user_agent=user_agent,
                ip_address=ip_address,
            )

    def test_valid_credentials_create_session_and_return_tokens(self) -> None:
        fake_db = _FakeAuthServiceSession([self.active_user])

        user, token_response = self._login(
            fake_db,
            email="  Sales.Exec@AiSalesFlow.LOCAL ",
            password=self.raw_password,
        )

        self.assertIs(user, self.active_user)
        self.assertIsInstance(token_response, TokenResponse)
        self.assertEqual(token_response.token_type, "bearer")
        self.assertEqual(
            token_response.expires_in,
            settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        self.assertEqual(len(fake_db.committed), 1)
        stored_session = fake_db.committed[0]
        self.assertEqual(stored_session.user_id, self.user_id)
        self.assertIsInstance(stored_session.token_family_id, uuid.UUID)
        self.assertIsInstance(stored_session.id, uuid.UUID)

    def test_refresh_token_is_hashed_and_not_stored_in_plaintext(self) -> None:
        fake_db = _FakeAuthServiceSession([self.active_user])

        _, token_response = self._login(
            fake_db,
            email=self.active_user.email,
            password=self.raw_password,
        )

        stored_session = fake_db.committed[0]
        raw_refresh = token_response.refresh_token
        self.assertNotEqual(stored_session.refresh_token_hash, raw_refresh)
        self.assertEqual(
            stored_session.refresh_token_hash,
            hash_refresh_token(raw_refresh),
        )
        self.assertEqual(len(stored_session.refresh_token_hash), 64)
        self.assertNotIn(raw_refresh, repr(stored_session))

    def test_access_token_contains_matching_user_and_session_ids(self) -> None:
        fake_db = _FakeAuthServiceSession([self.active_user])

        _, token_response = self._login(
            fake_db,
            email=self.active_user.email,
            password=self.raw_password,
        )

        stored_session = fake_db.committed[0]
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            claims = decode_access_token(token_response.access_token)

        self.assertEqual(claims["sub"], str(self.user_id))
        self.assertEqual(claims["sid"], str(stored_session.id))
        self.assertEqual(claims["type"], "access")

    def test_unknown_email_incorrect_password_and_inactive_user_share_same_error(
        self,
    ) -> None:
        cases = [
            ("unknown_email", "nobody@aisalesflow.local", self.raw_password),
            ("wrong_password", self.active_user.email, "WrongPassword!999"),
            ("inactive_user", self.inactive_user.email, self.raw_password),
        ]
        error_messages: list[str] = []

        for case_name, email, password in cases:
            with self.subTest(case=case_name):
                fake_db = _FakeAuthServiceSession(
                    [self.active_user, self.inactive_user]
                )
                with self.assertRaises(InvalidCredentialsError) as exc_ctx:
                    self._login(fake_db, email=email, password=password)
                error_messages.append(str(exc_ctx.exception))
                self.assertEqual(fake_db.events, [])
                self.assertEqual(fake_db.pending, [])
                self.assertEqual(fake_db.committed, [])

        self.assertEqual(len(set(error_messages)), 1)

    def test_session_expiry_uses_refresh_token_expire_days_setting(self) -> None:
        fake_db = _FakeAuthServiceSession([self.active_user])
        before = datetime.now(timezone.utc)

        with patch.object(settings, "REFRESH_TOKEN_EXPIRE_DAYS", 14):
            self._login(
                fake_db,
                email=self.active_user.email,
                password=self.raw_password,
            )

        after = datetime.now(timezone.utc)
        expires_at = fake_db.committed[0].expires_at
        self.assertEqual(expires_at.tzinfo, timezone.utc)
        self.assertGreaterEqual(expires_at, before + timedelta(days=14))
        self.assertLessEqual(expires_at, after + timedelta(days=14))

    def test_user_agent_and_ip_address_are_persisted_when_provided(self) -> None:
        fake_db = _FakeAuthServiceSession([self.active_user])

        self._login(
            fake_db,
            email=self.active_user.email,
            password=self.raw_password,
            user_agent="  Mozilla/5.0 (Windows NT 10.0; Win64; x64)  ",
            ip_address=" 192.168.1.42 ",
        )

        stored_session = fake_db.committed[0]
        self.assertEqual(
            stored_session.user_agent,
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        )
        self.assertEqual(stored_session.ip_address, "192.168.1.42")

        fake_db_blank = _FakeAuthServiceSession([self.active_user])
        self._login(
            fake_db_blank,
            email=self.active_user.email,
            password=self.raw_password,
            user_agent="   ",
            ip_address=None,
        )
        self.assertIsNone(fake_db_blank.committed[0].user_agent)
        self.assertIsNone(fake_db_blank.committed[0].ip_address)

    def test_commit_occurs_only_after_successful_token_generation(self) -> None:
        events: list[str] = []
        fake_db = _FakeAuthServiceSession([self.active_user], events=events)

        def _tracked_create_access_token(
            user_id: uuid.UUID, session_id: uuid.UUID
        ) -> str:
            events.append("create_access_token")
            return create_access_token(user_id, session_id)

        with patch(
            "app.modules.auth.service.create_access_token",
            side_effect=_tracked_create_access_token,
        ):
            self._login(
                fake_db,
                email=self.active_user.email,
                password=self.raw_password,
            )

        self.assertEqual(
            events,
            ["add", "flush", "create_access_token", "commit"],
        )

    def test_token_generation_failure_triggers_rollback_and_skips_commit(self) -> None:
        events: list[str] = []
        fake_db = _FakeAuthServiceSession([self.active_user], events=events)
        login_data = LoginRequest(
            email=self.active_user.email,
            password=self.raw_password,
        )

        with patch.object(settings, "SECRET_KEY", None):
            with self.assertRaises(ValueError):
                login_user(
                    db=fake_db,  # type: ignore[arg-type]
                    login_data=login_data,
                )

        self.assertEqual(events, ["add", "flush", "rollback"])
        self.assertEqual(fake_db.rolled_back_count, 1)
        self.assertEqual(fake_db.pending, [])
        self.assertEqual(fake_db.committed, [])

    def test_database_flush_and_commit_failures_trigger_rollback(self) -> None:
        flush_events: list[str] = []
        flush_fail_db = _FakeAuthServiceSession(
            [self.active_user],
            fail_on_flush=SQLAlchemyError("flush failed"),
            events=flush_events,
        )
        with self.assertRaises(SQLAlchemyError):
            self._login(
                flush_fail_db,
                email=self.active_user.email,
                password=self.raw_password,
            )
        self.assertEqual(flush_events, ["add", "flush", "rollback"])
        self.assertEqual(flush_fail_db.committed, [])

        commit_events: list[str] = []
        commit_fail_db = _FakeAuthServiceSession(
            [self.active_user],
            fail_on_commit=SQLAlchemyError("commit failed"),
            events=commit_events,
        )
        with self.assertRaises(SQLAlchemyError):
            self._login(
                commit_fail_db,
                email=self.active_user.email,
                password=self.raw_password,
            )
        self.assertEqual(commit_events, ["add", "flush", "commit", "rollback"])
        self.assertEqual(commit_fail_db.committed, [])


if __name__ == "__main__":
    unittest.main()
