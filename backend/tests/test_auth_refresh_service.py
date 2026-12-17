import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql.dml import Update
from sqlalchemy.sql.selectable import Select

from app.core.config import settings
from app.core.security import decode_access_token, hash_refresh_token
from app.modules.auth.models import UserSession
from app.modules.auth.schemas import RefreshTokenRequest, TokenResponse
from app.modules.auth.service import InvalidRefreshTokenError, refresh_user_session
from app.modules.users.models import User, UserRole

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class _FakeResult:
    def __init__(self, scalar_value: object) -> None:
        self._scalar = scalar_value

    def scalar_one_or_none(self) -> object:
        return self._scalar


class _SharedDatabaseState:
    """Thread-safe in-memory PostgreSQL table store enforcing FOR UPDATE semantics."""

    def __init__(self, users: list[User], sessions: list[UserSession]) -> None:
        self.users = users
        self.sessions = sessions
        self.row_lock = threading.Lock()


class _FakeTransactionalSession:
    """Session double supporting Select FOR UPDATE, Update, flush, commit, rollback."""

    def __init__(
        self,
        state: _SharedDatabaseState,
        *,
        fail_on_commit: Exception | None = None,
        events: list[str] | None = None,
        on_after_lock: threading.Barrier | None = None,
    ) -> None:
        self.state = state
        self.fail_on_commit = fail_on_commit
        self.events = events if events is not None else []
        self.on_after_lock = on_after_lock
        self._holds_lock = False
        self._pending_inserts: list[UserSession] = []
        self._pending_updates: list[tuple[uuid.UUID, datetime, str]] = []
        self._snapshots: dict[uuid.UUID, tuple[object, ...]] = {}
        self.for_update_seen = False

    def _snapshot_session(self, s: UserSession) -> None:
        if s.id not in self._snapshots:
            self._snapshots[s.id] = (
                s.last_used_at,
                s.revoked_at,
                s.revoked_reason,
                s.replaced_by_session_id,
            )

    def execute(self, statement: object) -> _FakeResult:
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)

        if isinstance(statement, Select):
            if "FROM user_sessions" in sql:
                assert "FOR UPDATE" in sql
                self.for_update_seen = True
                self.state.row_lock.acquire()
                self._holds_lock = True
                if self.on_after_lock is not None:
                    # Release barrier inside lock only if configured, or let callers
                    # synchronize after lock is released; barrier passed externally.
                    pass
                target_hash = params["refresh_token_hash_1"]
                matched = next(
                    (
                        s
                        for s in self.state.sessions
                        if s.refresh_token_hash == target_hash
                    ),
                    None,
                )
                if matched is not None:
                    self._snapshot_session(matched)
                return _FakeResult(matched)

            if "FROM users" in sql:
                target_id = params["id_1"]
                matched_user = next(
                    (u for u in self.state.users if u.id == target_id),
                    None,
                )
                return _FakeResult(matched_user)

        if isinstance(statement, Update):
            assert "UPDATE user_sessions" in sql
            family_id = params["token_family_id_1"]
            revoked_at = params["revoked_at"]
            revoked_reason = params["revoked_reason"]
            self._pending_updates.append((family_id, revoked_at, revoked_reason))
            return _FakeResult(None)

        raise AssertionError(f"Unexpected statement: {sql}")

    def add(self, instance: UserSession) -> None:
        self.events.append("add")
        self._pending_inserts.append(instance)

    def flush(self) -> None:
        self.events.append("flush")
        for item in self._pending_inserts:
            if item.id is None:
                item.id = uuid.uuid4()

    def commit(self) -> None:
        self.events.append("commit")
        try:
            if self.fail_on_commit is not None:
                raise self.fail_on_commit
            for family_id, revoked_at, revoked_reason in self._pending_updates:
                for session in self.state.sessions:
                    if (
                        session.token_family_id == family_id
                        and session.revoked_at is None
                    ):
                        session.revoked_at = revoked_at
                        session.revoked_reason = revoked_reason
            self.state.sessions.extend(self._pending_inserts)
            self._pending_inserts.clear()
            self._pending_updates.clear()
            self._snapshots.clear()
        finally:
            if self._holds_lock:
                self._holds_lock = False
                self.state.row_lock.release()

    def rollback(self) -> None:
        self.events.append("rollback")
        try:
            for session in self.state.sessions:
                if session.id in self._snapshots:
                    (
                        session.last_used_at,
                        session.revoked_at,
                        session.revoked_reason,
                        session.replaced_by_session_id,
                    ) = self._snapshots[session.id]
            self._pending_inserts.clear()
            self._pending_updates.clear()
            self._snapshots.clear()
        finally:
            if self._holds_lock:
                self._holds_lock = False
                self.state.row_lock.release()

    def close(self) -> None:
        if self._holds_lock:
            self._holds_lock = False
            self.state.row_lock.release()


class AuthRefreshServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.user_id = uuid.uuid4()
        self.family_id = uuid.uuid4()
        self.other_family_id = uuid.uuid4()

        self.active_user = User(
            id=self.user_id,
            full_name="Sales Manager",
            email="manager@aisalesflow.local",
            password_hash="not-used-in-refresh",
            role=UserRole.SALES_MANAGER,
            is_active=True,
        )

        self.raw_refresh_1 = "initial-opaque-refresh-token-value-12345"
        self.session_1 = UserSession(
            id=uuid.uuid4(),
            user_id=self.user_id,
            token_family_id=self.family_id,
            refresh_token_hash=hash_refresh_token(self.raw_refresh_1),
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )
        self.unrelated_session = UserSession(
            id=uuid.uuid4(),
            user_id=self.user_id,
            token_family_id=self.other_family_id,
            refresh_token_hash=hash_refresh_token("other-family-token-value-999"),
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )

    def _run_refresh(
        self,
        db: _FakeTransactionalSession,
        token: str,
        *,
        user_agent: str | None = "AI-SalesFlow-Test/1.0",
        ip_address: str | None = "10.0.0.5",
    ) -> TokenResponse:
        request_data = RefreshTokenRequest(refresh_token=token)
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            try:
                return refresh_user_session(
                    db=db,  # type: ignore[arg-type]
                    refresh_data=request_data,
                    user_agent=user_agent,
                    ip_address=ip_address,
                )
            finally:
                db.close()

    def test_valid_refresh_rotates_session_and_returns_new_tokens(self) -> None:
        state = _SharedDatabaseState([self.active_user], [self.session_1])
        db = _FakeTransactionalSession(state)

        response = self._run_refresh(db, self.raw_refresh_1)

        self.assertTrue(db.for_update_seen)
        self.assertIsInstance(response, TokenResponse)
        self.assertEqual(response.token_type, "bearer")
        self.assertEqual(
            response.expires_in,
            settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        self.assertNotEqual(response.refresh_token, self.raw_refresh_1)

        self.assertEqual(len(state.sessions), 2)
        new_session = state.sessions[1]
        self.assertEqual(new_session.user_id, self.user_id)
        self.assertEqual(new_session.token_family_id, self.family_id)
        self.assertEqual(
            new_session.refresh_token_hash,
            hash_refresh_token(response.refresh_token),
        )
        self.assertNotIn(response.refresh_token, repr(new_session))
        self.assertEqual(new_session.user_agent, "AI-SalesFlow-Test/1.0")
        self.assertEqual(new_session.ip_address, "10.0.0.5")
        self.assertIsNone(new_session.revoked_at)

        self.assertIsNotNone(self.session_1.revoked_at)
        self.assertIsNotNone(self.session_1.last_used_at)
        self.assertEqual(self.session_1.revoked_reason, "rotated")
        self.assertEqual(self.session_1.replaced_by_session_id, new_session.id)

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            claims = decode_access_token(response.access_token)
        self.assertEqual(claims["sub"], str(self.user_id))
        self.assertEqual(claims["sid"], str(new_session.id))

    def test_expired_refresh_token_is_rejected_without_creating_session(self) -> None:
        self.session_1.expires_at = self.now - timedelta(seconds=1)
        state = _SharedDatabaseState([self.active_user], [self.session_1])
        db = _FakeTransactionalSession(state)

        with self.assertRaises(InvalidRefreshTokenError):
            self._run_refresh(db, self.raw_refresh_1)

        self.assertEqual(len(state.sessions), 1)
        self.assertIsNone(self.session_1.revoked_at)
        self.assertIsNone(self.session_1.replaced_by_session_id)

    def test_unknown_refresh_token_is_rejected_with_generic_error(self) -> None:
        state = _SharedDatabaseState([self.active_user], [self.session_1])
        db = _FakeTransactionalSession(state)

        with self.assertRaises(InvalidRefreshTokenError) as exc_ctx:
            self._run_refresh(db, "non-existent-refresh-token-value")

        self.assertEqual(str(exc_ctx.exception), "Invalid or expired refresh token.")
        self.assertEqual(len(state.sessions), 1)

    def test_revoked_token_is_rejected_and_revokes_family(self) -> None:
        self.session_1.revoked_at = self.now - timedelta(minutes=2)
        self.session_1.revoked_reason = "logout"
        sibling_active = UserSession(
            id=uuid.uuid4(),
            user_id=self.user_id,
            token_family_id=self.family_id,
            refresh_token_hash=hash_refresh_token("sibling-active-token"),
            expires_at=self.now + timedelta(days=7),
            revoked_at=None,
        )
        state = _SharedDatabaseState(
            [self.active_user],
            [self.session_1, sibling_active, self.unrelated_session],
        )
        db = _FakeTransactionalSession(state)

        with self.assertRaises(InvalidRefreshTokenError):
            self._run_refresh(db, self.raw_refresh_1)

        self.assertIsNotNone(sibling_active.revoked_at)
        self.assertEqual(sibling_active.revoked_reason, "token_reuse_detected")
        self.assertIsNone(self.unrelated_session.revoked_at)

    def test_reuse_of_rotated_token_revokes_entire_token_family_only(self) -> None:
        state = _SharedDatabaseState(
            [self.active_user],
            [self.session_1, self.unrelated_session],
        )

        # Legitimate rotation: session_1 -> session_2
        resp_1 = self._run_refresh(_FakeTransactionalSession(state), self.raw_refresh_1)
        session_2 = state.sessions[2]
        self.assertIsNone(session_2.revoked_at)

        # Replay of already-rotated raw_refresh_1 must fail and revoke session_2 too
        with self.assertRaises(InvalidRefreshTokenError):
            self._run_refresh(_FakeTransactionalSession(state), self.raw_refresh_1)

        self.assertIsNotNone(session_2.revoked_at)
        self.assertEqual(session_2.revoked_reason, "token_reuse_detected")
        self.assertIsNone(self.unrelated_session.revoked_at)
        self.assertEqual(len(state.sessions), 3)

        # Subsequent attempt with session_2's token must now fail as well
        with self.assertRaises(InvalidRefreshTokenError):
            self._run_refresh(_FakeTransactionalSession(state), resp_1.refresh_token)

    def test_inactive_user_is_rejected(self) -> None:
        self.active_user.is_active = False
        state = _SharedDatabaseState([self.active_user], [self.session_1])
        db = _FakeTransactionalSession(state)

        with self.assertRaises(InvalidRefreshTokenError) as exc_ctx:
            self._run_refresh(db, self.raw_refresh_1)

        self.assertEqual(str(exc_ctx.exception), "Invalid or expired refresh token.")
        self.assertEqual(len(state.sessions), 1)
        self.assertIsNone(self.session_1.revoked_at)

    def test_concurrent_refresh_attempts_allow_at_most_one_and_revoke_reuse(self) -> None:
        state = _SharedDatabaseState([self.active_user], [self.session_1])
        start_barrier = threading.Barrier(2)
        results: list[object] = []
        results_lock = threading.Lock()

        def worker() -> None:
            db = _FakeTransactionalSession(state)
            start_barrier.wait(timeout=5)
            try:
                outcome: object = self._run_refresh(db, self.raw_refresh_1)
            except InvalidRefreshTokenError as exc:
                outcome = exc
            with results_lock:
                results.append(outcome)

        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        self.assertEqual(len(results), 2)
        successes = [r for r in results if isinstance(r, TokenResponse)]
        failures = [r for r in results if isinstance(r, InvalidRefreshTokenError)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 1)

        # Because the losing concurrent attempt observed an already-rotated token,
        # the token family is revoked for safety.
        self.assertEqual(len(state.sessions), 2)
        new_session = state.sessions[1]
        self.assertIsNotNone(new_session.revoked_at)
        self.assertEqual(new_session.revoked_reason, "token_reuse_detected")

    def test_token_generation_or_commit_failure_rolls_back_atomically(self) -> None:
        state = _SharedDatabaseState([self.active_user], [self.session_1])

        # Failure during JWT generation
        jwt_fail_events: list[str] = []
        jwt_fail_db = _FakeTransactionalSession(state, events=jwt_fail_events)
        with patch.object(settings, "SECRET_KEY", None):
            with self.assertRaises(ValueError):
                try:
                    refresh_user_session(
                        db=jwt_fail_db,  # type: ignore[arg-type]
                        refresh_data=RefreshTokenRequest(
                            refresh_token=self.raw_refresh_1
                        ),
                    )
                finally:
                    jwt_fail_db.close()

        self.assertEqual(jwt_fail_events, ["add", "flush", "rollback"])
        self.assertEqual(len(state.sessions), 1)
        self.assertIsNone(self.session_1.revoked_at)
        self.assertIsNone(self.session_1.replaced_by_session_id)

        # Failure during DB commit
        commit_fail_events: list[str] = []
        commit_fail_db = _FakeTransactionalSession(
            state,
            fail_on_commit=SQLAlchemyError("commit failed"),
            events=commit_fail_events,
        )
        with self.assertRaises(SQLAlchemyError):
            self._run_refresh(commit_fail_db, self.raw_refresh_1)

        self.assertEqual(commit_fail_events, ["add", "flush", "commit", "rollback"])
        self.assertEqual(len(state.sessions), 1)
        self.assertIsNone(self.session_1.revoked_at)
        self.assertIsNone(self.session_1.revoked_reason)
        self.assertIsNone(self.session_1.replaced_by_session_id)


if __name__ == "__main__":
    unittest.main()
