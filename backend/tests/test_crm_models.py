import importlib.util
import unittest
import uuid
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import configure_mappers

from app.core.enums import (
    CompanySize,
    LeadActivityType,
    LeadPriority,
    LeadSource,
    LeadStatus,
)
from app.db.base import Base
from app.db.model_registry import Company, Contact, Lead, LeadActivity

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_migration_module():
    migration_path = (
        BACKEND_DIR / "alembic" / "versions" / "9cf639676a72_create_crm_tables.py"
    )
    spec = importlib.util.spec_from_file_location("migration_crm_tables", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestCRMModelMetadata(unittest.TestCase):
    def test_all_models_registered_and_mappers_configure_cleanly(self) -> None:
        configure_mappers()
        for table_name in (
            "users",
            "user_sessions",
            "companies",
            "contacts",
            "leads",
            "lead_activities",
        ):
            self.assertIn(table_name, Base.metadata.tables)

        self.assertIs(Company.__table__, Base.metadata.tables["companies"])
        self.assertIs(Contact.__table__, Base.metadata.tables["contacts"])
        self.assertIs(Lead.__table__, Base.metadata.tables["leads"])
        self.assertIs(LeadActivity.__table__, Base.metadata.tables["lead_activities"])

    def _assert_uuid_pk(self, col) -> None:
        self.assertTrue(col.primary_key)
        self.assertIsInstance(col.type, Uuid)
        self.assertTrue(col.type.as_uuid)
        self.assertIsNotNone(col.default)
        self.assertTrue(col.default.is_callable)
        self.assertIs(getattr(col.default.arg, "__wrapped__", col.default.arg), uuid.uuid4)
        self.assertIsInstance(col.default.arg(None), uuid.UUID)
        self.assertIsNotNone(col.server_default)
        self.assertEqual(str(col.server_default.arg), "gen_random_uuid()")

    def _assert_tz_datetime(self, col, *, nullable: bool, has_server_now: bool) -> None:
        self.assertIsInstance(col.type, DateTime)
        self.assertTrue(col.type.timezone)
        self.assertEqual(col.nullable, nullable)
        if has_server_now:
            self.assertIsNotNone(col.server_default)
            self.assertEqual(col.server_default.arg.name, "now")

    def test_company_schema_constraints_and_indexes(self) -> None:
        table = Company.__table__
        self.assertEqual(
            list(table.c.keys()),
            [
                "id",
                "name",
                "normalized_name",
                "website",
                "domain",
                "industry",
                "company_size",
                "country",
                "city",
                "linkedin_url",
                "description",
                "created_by_id",
                "is_archived",
                "created_at",
                "updated_at",
            ],
        )

        self._assert_uuid_pk(table.c.id)
        self.assertIsInstance(table.c.name.type, String)
        self.assertEqual(table.c.name.type.length, 200)
        self.assertFalse(table.c.name.nullable)

        self.assertIsInstance(table.c.normalized_name.type, String)
        self.assertEqual(table.c.normalized_name.type.length, 200)
        self.assertFalse(table.c.normalized_name.nullable)

        self.assertIsInstance(table.c.description.type, Text)
        self.assertTrue(table.c.description.nullable)

        size_type = table.c.company_size.type
        self.assertIsInstance(size_type, SAEnum)
        self.assertFalse(size_type.native_enum)
        self.assertTrue(size_type.create_constraint)
        self.assertEqual(size_type.enums, [m.value for m in CompanySize])
        self.assertTrue(table.c.company_size.nullable)

        self.assertIsInstance(table.c.is_archived.type, Boolean)
        self.assertFalse(table.c.is_archived.nullable)
        self.assertFalse(table.c.is_archived.default.arg)
        self.assertEqual(str(table.c.is_archived.server_default.arg), "false")

        self._assert_tz_datetime(table.c.created_at, nullable=False, has_server_now=True)
        self._assert_tz_datetime(table.c.updated_at, nullable=False, has_server_now=True)
        self.assertIsNotNone(table.c.updated_at.onupdate)

        fks = {fk.parent.name: fk for fk in table.foreign_keys}
        self.assertEqual(set(fks.keys()), {"created_by_id"})
        self.assertEqual(fks["created_by_id"].target_fullname, "users.id")
        self.assertEqual(fks["created_by_id"].ondelete, "RESTRICT")

        check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        self.assertEqual(
            check_names,
            {
                "ck_companies_name_not_blank",
                "ck_companies_normalized_name_valid",
                "ck_companies_domain_lowercase",
                "ck_companies_company_size",
            },
        )

        indexes = {idx.name: idx for idx in table.indexes}
        self.assertEqual(
            set(indexes.keys()),
            {
                "uq_companies_active_domain",
                "ix_companies_normalized_name",
                "ix_companies_is_archived_created_at",
            },
        )
        domain_idx = indexes["uq_companies_active_domain"]
        self.assertTrue(domain_idx.unique)
        self.assertEqual([c.name for c in domain_idx.columns], ["domain"])
        self.assertEqual(
            str(domain_idx.dialect_options["postgresql"]["where"]),
            "domain IS NOT NULL AND is_archived = false",
        )
        self.assertEqual(
            [c.name for c in indexes["ix_companies_is_archived_created_at"].columns],
            ["is_archived", "created_at"],
        )

    def test_contact_schema_constraints_and_indexes(self) -> None:
        table = Contact.__table__
        self.assertEqual(
            list(table.c.keys()),
            [
                "id",
                "company_id",
                "full_name",
                "email",
                "phone",
                "job_title",
                "linkedin_url",
                "is_primary",
                "notes",
                "created_by_id",
                "is_archived",
                "created_at",
                "updated_at",
            ],
        )
        self._assert_uuid_pk(table.c.id)
        self.assertTrue(table.c.company_id.nullable)
        self.assertFalse(table.c.full_name.nullable)
        self.assertEqual(table.c.full_name.type.length, 150)
        self.assertEqual(table.c.phone.type.length, 32)
        self.assertEqual(table.c.job_title.type.length, 120)
        self.assertEqual(table.c.linkedin_url.type.length, 500)
        self.assertIsInstance(table.c.notes.type, Text)

        self.assertIsInstance(table.c.is_primary.type, Boolean)
        self.assertFalse(table.c.is_primary.nullable)
        self.assertFalse(table.c.is_primary.default.arg)
        self.assertEqual(str(table.c.is_primary.server_default.arg), "false")

        self.assertIsInstance(table.c.is_archived.type, Boolean)
        self.assertFalse(table.c.is_archived.nullable)
        self.assertFalse(table.c.is_archived.default.arg)
        self.assertEqual(str(table.c.is_archived.server_default.arg), "false")

        self._assert_tz_datetime(table.c.created_at, nullable=False, has_server_now=True)
        self._assert_tz_datetime(table.c.updated_at, nullable=False, has_server_now=True)

        fks = {fk.parent.name: fk for fk in table.foreign_keys}
        self.assertEqual(set(fks.keys()), {"company_id", "created_by_id"})
        self.assertEqual(fks["company_id"].target_fullname, "companies.id")
        self.assertEqual(fks["company_id"].ondelete, "RESTRICT")
        self.assertEqual(fks["created_by_id"].target_fullname, "users.id")
        self.assertEqual(fks["created_by_id"].ondelete, "RESTRICT")

        check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        self.assertEqual(
            check_names,
            {
                "ck_contacts_full_name_not_blank",
                "ck_contacts_email_lowercase",
            },
        )

        indexes = {idx.name: idx for idx in table.indexes}
        self.assertEqual(
            set(indexes.keys()),
            {
                "ix_contacts_company_id",
                "uq_contacts_active_email",
                "uq_contacts_active_primary_per_company",
            },
        )
        self.assertTrue(indexes["uq_contacts_active_email"].unique)
        self.assertEqual(
            str(indexes["uq_contacts_active_email"].dialect_options["postgresql"]["where"]),
            "email IS NOT NULL AND is_archived = false",
        )
        primary_idx = indexes["uq_contacts_active_primary_per_company"]
        self.assertTrue(primary_idx.unique)
        self.assertEqual([c.name for c in primary_idx.columns], ["company_id"])
        self.assertEqual(
            str(primary_idx.dialect_options["postgresql"]["where"]),
            "company_id IS NOT NULL AND is_primary = true AND is_archived = false",
        )

    def test_lead_schema_enums_defaults_constraints_and_indexes(self) -> None:
        table = Lead.__table__
        self.assertEqual(
            list(table.c.keys()),
            [
                "id",
                "title",
                "description",
                "company_id",
                "primary_contact_id",
                "status",
                "priority",
                "source",
                "estimated_budget",
                "currency",
                "assigned_to_id",
                "created_by_id",
                "last_activity_at",
                "next_follow_up_at",
                "close_reason",
                "closed_at",
                "is_archived",
                "created_at",
                "updated_at",
            ],
        )
        self._assert_uuid_pk(table.c.id)
        self.assertFalse(table.c.title.nullable)
        self.assertEqual(table.c.title.type.length, 200)
        self.assertTrue(table.c.company_id.nullable)
        self.assertTrue(table.c.primary_contact_id.nullable)
        self.assertTrue(table.c.assigned_to_id.nullable)
        self.assertFalse(table.c.created_by_id.nullable)

        enum_specs = [
            ("status", LeadStatus, LeadStatus.NEW, "'new'"),
            ("priority", LeadPriority, LeadPriority.MEDIUM, "'medium'"),
            ("source", LeadSource, LeadSource.OTHER, "'other'"),
        ]
        for col_name, enum_cls, py_default, srv_default in enum_specs:
            col = table.c[col_name]
            self.assertIsInstance(col.type, SAEnum)
            self.assertFalse(col.type.native_enum)
            self.assertTrue(col.type.create_constraint)
            self.assertEqual(col.type.enums, [m.value for m in enum_cls])
            self.assertFalse(col.nullable)
            self.assertEqual(col.default.arg, py_default)
            self.assertEqual(str(col.server_default.arg), srv_default)

        budget_col = table.c.estimated_budget
        self.assertIsInstance(budget_col.type, Numeric)
        self.assertEqual(budget_col.type.precision, 12)
        self.assertEqual(budget_col.type.scale, 2)
        self.assertTrue(budget_col.nullable)

        currency_col = table.c.currency
        self.assertIsInstance(currency_col.type, String)
        self.assertEqual(currency_col.type.length, 3)
        self.assertFalse(currency_col.nullable)
        self.assertEqual(currency_col.default.arg, "USD")
        self.assertEqual(str(currency_col.server_default.arg), "'USD'")

        self.assertEqual(table.c.close_reason.type.length, 300)
        for nullable_dt in ("last_activity_at", "next_follow_up_at", "closed_at"):
            self._assert_tz_datetime(table.c[nullable_dt], nullable=True, has_server_now=False)
        self._assert_tz_datetime(table.c.created_at, nullable=False, has_server_now=True)
        self._assert_tz_datetime(table.c.updated_at, nullable=False, has_server_now=True)

        fks = {fk.parent.name: fk for fk in table.foreign_keys}
        self.assertEqual(
            set(fks.keys()),
            {"company_id", "primary_contact_id", "assigned_to_id", "created_by_id"},
        )
        self.assertEqual(fks["company_id"].target_fullname, "companies.id")
        self.assertEqual(fks["primary_contact_id"].target_fullname, "contacts.id")
        self.assertEqual(fks["assigned_to_id"].target_fullname, "users.id")
        self.assertEqual(fks["created_by_id"].target_fullname, "users.id")
        for fk in fks.values():
            self.assertEqual(fk.ondelete, "RESTRICT")

        check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        self.assertEqual(
            check_names,
            {
                "ck_leads_title_not_blank",
                "ck_leads_estimated_budget_non_negative",
                "ck_leads_currency_iso_code",
                "ck_leads_lead_status",
                "ck_leads_lead_priority",
                "ck_leads_lead_source",
            },
        )

        indexes = {idx.name: [c.name for c in idx.columns] for idx in table.indexes}
        self.assertEqual(
            indexes,
            {
                "ix_leads_status_is_archived": ["status", "is_archived"],
                "ix_leads_assigned_to_id_status": ["assigned_to_id", "status"],
                "ix_leads_company_id": ["company_id"],
                "ix_leads_created_at": ["created_at"],
            },
        )

    def test_lead_activity_schema_jsonb_constraints_and_indexes(self) -> None:
        table = LeadActivity.__table__
        self.assertEqual(
            list(table.c.keys()),
            [
                "id",
                "lead_id",
                "actor_id",
                "activity_type",
                "summary",
                "details",
                "metadata_json",
                "occurred_at",
                "created_at",
            ],
        )
        self._assert_uuid_pk(table.c.id)
        self.assertFalse(table.c.lead_id.nullable)
        self.assertTrue(table.c.actor_id.nullable)

        act_type = table.c.activity_type.type
        self.assertIsInstance(act_type, SAEnum)
        self.assertFalse(act_type.native_enum)
        self.assertTrue(act_type.create_constraint)
        self.assertEqual(act_type.enums, [m.value for m in LeadActivityType])
        self.assertFalse(table.c.activity_type.nullable)

        self.assertFalse(table.c.summary.nullable)
        self.assertEqual(table.c.summary.type.length, 255)
        self.assertIsInstance(table.c.details.type, Text)
        self.assertIsInstance(table.c.metadata_json.type, JSONB)
        self.assertTrue(table.c.metadata_json.nullable)

        self._assert_tz_datetime(table.c.occurred_at, nullable=False, has_server_now=True)
        self.assertIsNotNone(table.c.occurred_at.default)
        self._assert_tz_datetime(table.c.created_at, nullable=False, has_server_now=True)

        fks = {fk.parent.name: fk for fk in table.foreign_keys}
        self.assertEqual(set(fks.keys()), {"lead_id", "actor_id"})
        self.assertEqual(fks["lead_id"].target_fullname, "leads.id")
        self.assertEqual(fks["lead_id"].ondelete, "RESTRICT")
        self.assertEqual(fks["actor_id"].target_fullname, "users.id")
        self.assertEqual(fks["actor_id"].ondelete, "RESTRICT")

        check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        self.assertEqual(
            check_names,
            {
                "ck_lead_activities_summary_not_blank",
                "ck_lead_activities_lead_activity_type",
            },
        )

        indexes = {idx.name: [c.name for c in idx.columns] for idx in table.indexes}
        self.assertEqual(
            indexes,
            {"ix_lead_activities_lead_id_occurred_at": ["lead_id", "occurred_at"]},
        )

    def test_relationships_and_safe_repr(self) -> None:
        configure_mappers()

        self.assertEqual(Company.contacts.property.back_populates, "company")
        self.assertEqual(Contact.company.property.back_populates, "contacts")
        self.assertEqual(Company.leads.property.back_populates, "company")
        self.assertEqual(Lead.company.property.back_populates, "leads")
        self.assertEqual(Contact.leads.property.back_populates, "primary_contact")
        self.assertEqual(Lead.primary_contact.property.back_populates, "leads")
        self.assertEqual(Lead.activities.property.back_populates, "lead")
        self.assertEqual(LeadActivity.lead.property.back_populates, "activities")

        for rel in (
            Company.created_by,
            Company.contacts,
            Company.leads,
            Contact.company,
            Contact.created_by,
            Contact.leads,
            Lead.company,
            Lead.primary_contact,
            Lead.assigned_to,
            Lead.created_by,
            Lead.activities,
            LeadActivity.lead,
            LeadActivity.actor,
        ):
            self.assertEqual(rel.property.lazy, "raise")

        self.assertEqual(
            {col.name for col in Lead.assigned_to.property.local_columns},
            {"assigned_to_id"},
        )
        self.assertEqual(
            {col.name for col in Lead.created_by.property.local_columns},
            {"created_by_id"},
        )

        company = Company(name="Acme Labs", normalized_name="acme labs", created_by_id=uuid.uuid4())
        contact = Contact(full_name="Jane Doe", created_by_id=uuid.uuid4())
        lead = Lead(title="CRM Build", created_by_id=uuid.uuid4())
        activity = LeadActivity(
            lead_id=uuid.uuid4(),
            activity_type=LeadActivityType.LEAD_CREATED,
            summary="Lead created",
        )
        self.assertIn("Company", repr(company))
        self.assertIn("Contact", repr(contact))
        self.assertIn("Lead", repr(lead))
        self.assertIn("LeadActivity", repr(activity))


class TestCRMMigrationStructure(unittest.TestCase):
    def test_alembic_revision_chain_and_upgrade_downgrade_order(self) -> None:
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        script = ScriptDirectory.from_config(cfg)

        heads = script.get_heads()
        self.assertEqual(heads, ["9cf639676a72"])

        rev = script.get_revision("9cf639676a72")
        self.assertEqual(rev.down_revision, "17b421e45720")

        migration_module = _load_migration_module()
        self.assertEqual(migration_module.revision, "9cf639676a72")
        self.assertEqual(migration_module.down_revision, "17b421e45720")

        source = (
            BACKEND_DIR / "alembic" / "versions" / "9cf639676a72_create_crm_tables.py"
        ).read_text(encoding="utf-8")

        upgrade_body = source.split("def upgrade()", 1)[1].split("def downgrade()", 1)[0]
        downgrade_body = source.split("def downgrade()", 1)[1]

        # Parent tables must be created before dependent child tables.
        self.assertLess(
            upgrade_body.index("create_table('companies'"),
            upgrade_body.index("create_table('contacts'"),
        )
        self.assertLess(
            upgrade_body.index("create_table('contacts'"),
            upgrade_body.index("create_table('leads'"),
        )
        self.assertLess(
            upgrade_body.index("create_table('leads'"),
            upgrade_body.index("create_table('lead_activities'"),
        )

        # Downgrade must drop child tables in reverse dependency order.
        self.assertLess(
            downgrade_body.index("drop_table('lead_activities')"),
            downgrade_body.index("drop_table('leads')"),
        )
        self.assertLess(
            downgrade_body.index("drop_table('leads')"),
            downgrade_body.index("drop_table('contacts')"),
        )
        self.assertLess(
            downgrade_body.index("drop_table('contacts')"),
            downgrade_body.index("drop_table('companies')"),
        )


if __name__ == "__main__":
    unittest.main()
