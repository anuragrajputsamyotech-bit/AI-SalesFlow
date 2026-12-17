import unittest
import uuid

from sqlalchemy import DateTime, String, Uuid

from app.db.base import Base
from app.db.model_registry import UserSession


class TestUserSessionModel(unittest.TestCase):
    def test_user_session_table_registered_in_metadata(self) -> None:
        self.assertIn("user_sessions", Base.metadata.tables)
        self.assertIn("users", Base.metadata.tables)
        self.assertIs(UserSession.__table__, Base.metadata.tables["user_sessions"])

    def test_columns_types_nullability_and_defaults(self) -> None:
        table = UserSession.__table__
        expected_columns = [
            "id",
            "user_id",
            "token_family_id",
            "refresh_token_hash",
            "replaced_by_session_id",
            "expires_at",
            "created_at",
            "last_used_at",
            "revoked_at",
            "revoked_reason",
            "user_agent",
            "ip_address",
        ]
        self.assertEqual(list(table.c.keys()), expected_columns)

        id_col = table.c.id
        self.assertTrue(id_col.primary_key)
        self.assertIsInstance(id_col.type, Uuid)
        self.assertTrue(id_col.type.as_uuid)
        self.assertIsNotNone(id_col.default)
        self.assertTrue(id_col.default.is_callable)
        self.assertIs(getattr(id_col.default.arg, "__wrapped__", id_col.default.arg), uuid.uuid4)
        self.assertIsInstance(id_col.default.arg(None), uuid.UUID)
        self.assertIsNotNone(id_col.server_default)
        self.assertEqual(str(id_col.server_default.arg), "gen_random_uuid()")

        user_id_col = table.c.user_id
        self.assertIsInstance(user_id_col.type, Uuid)
        self.assertTrue(user_id_col.type.as_uuid)
        self.assertFalse(user_id_col.nullable)

        family_col = table.c.token_family_id
        self.assertIsInstance(family_col.type, Uuid)
        self.assertTrue(family_col.type.as_uuid)
        self.assertFalse(family_col.nullable)

        hash_col = table.c.refresh_token_hash
        self.assertIsInstance(hash_col.type, String)
        self.assertEqual(hash_col.type.length, 64)
        self.assertFalse(hash_col.nullable)

        replaced_col = table.c.replaced_by_session_id
        self.assertIsInstance(replaced_col.type, Uuid)
        self.assertTrue(replaced_col.type.as_uuid)
        self.assertTrue(replaced_col.nullable)

        expires_col = table.c.expires_at
        self.assertIsInstance(expires_col.type, DateTime)
        self.assertTrue(expires_col.type.timezone)
        self.assertFalse(expires_col.nullable)

        created_col = table.c.created_at
        self.assertIsInstance(created_col.type, DateTime)
        self.assertTrue(created_col.type.timezone)
        self.assertFalse(created_col.nullable)
        self.assertIsNotNone(created_col.server_default)
        self.assertEqual(created_col.server_default.arg.name, "now")

        for nullable_dt_name in ("last_used_at", "revoked_at"):
            col = table.c[nullable_dt_name]
            self.assertIsInstance(col.type, DateTime)
            self.assertTrue(col.type.timezone)
            self.assertTrue(col.nullable)

        reason_col = table.c.revoked_reason
        self.assertIsInstance(reason_col.type, String)
        self.assertEqual(reason_col.type.length, 50)
        self.assertTrue(reason_col.nullable)

        ua_col = table.c.user_agent
        self.assertIsInstance(ua_col.type, String)
        self.assertEqual(ua_col.type.length, 512)
        self.assertTrue(ua_col.nullable)

        ip_col = table.c.ip_address
        self.assertIsInstance(ip_col.type, String)
        self.assertEqual(ip_col.type.length, 45)
        self.assertTrue(ip_col.nullable)

    def test_foreign_keys_and_on_delete_behavior(self) -> None:
        table = UserSession.__table__
        fks = {fk.parent.name: fk for fk in table.foreign_keys}
        self.assertEqual(set(fks.keys()), {"user_id", "replaced_by_session_id"})

        self.assertEqual(fks["user_id"].target_fullname, "users.id")
        self.assertEqual(fks["user_id"].ondelete, "CASCADE")

        self.assertEqual(fks["replaced_by_session_id"].target_fullname, "user_sessions.id")
        self.assertEqual(fks["replaced_by_session_id"].ondelete, "SET NULL")

    def test_constraints_and_indexes_without_redundancy(self) -> None:
        table = UserSession.__table__
        constraint_names = {c.name for c in table.constraints}
        self.assertIn("pk_user_sessions", constraint_names)
        self.assertIn("uq_user_sessions_refresh_token_hash", constraint_names)
        self.assertIn("ck_user_sessions_refresh_token_hash_len", constraint_names)

        indexes = {idx.name: [col.name for col in idx.columns] for idx in table.indexes}
        self.assertEqual(
            indexes,
            {
                "ix_user_sessions_user_id_revoked_at": ["user_id", "revoked_at"],
                "ix_user_sessions_token_family_id": ["token_family_id"],
            },
        )

    def test_repr_does_not_expose_refresh_token_hash(self) -> None:
        secret_hash = "a" * 64
        session = UserSession(
            id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            token_family_id=uuid.uuid4(),
            refresh_token_hash=secret_hash,
        )
        rendered = repr(session)
        self.assertNotIn(secret_hash, rendered)
        self.assertIn("UserSession", rendered)


if __name__ == "__main__":
    unittest.main()
