import asyncio
import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import status
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql.selectable import Select

from app.core.config import settings
from app.core.enums import CompanySize
from app.core.permissions import AccessContext, AccessScope, Permission
from app.core.security import create_access_token
from app.core.validators import normalize_and_validate_url
from app.db.database import get_db
from app.main import app
from app.modules.auth.dependencies import get_access_context
from app.modules.auth.models import UserSession
from app.modules.companies.models import Company
from app.modules.companies.schemas import CompanyCreateRequest
from app.modules.companies.service import (
    DuplicateCompanyDomainError,
    create_company,
)
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactCreateRequest
from app.modules.contacts.service import (
    DuplicateContactEmailError,
    DuplicatePrimaryContactError,
    create_contact,
)
from app.modules.leads.models import Lead
from app.modules.users.models import User, UserRole

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


def _make_pg_integrity_error(sqlstate: str, constraint_name: str | None) -> IntegrityError:
    diag = SimpleNamespace(constraint_name=constraint_name)
    orig = Exception(f"PG error sqlstate={sqlstate} constraint={constraint_name}")
    orig.sqlstate = sqlstate
    orig.diag = diag
    return IntegrityError("INSERT/UPDATE", {}, orig)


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


class _FakeCRMStore:
    def __init__(
        self,
        users: list[User],
        sessions: list[UserSession],
        companies: list[Company] | None = None,
        contacts: list[Contact] | None = None,
        leads: list[Lead] | None = None,
    ) -> None:
        self.users = users
        self.sessions = sessions
        self.companies = companies if companies is not None else []
        self.contacts = contacts if contacts is not None else []
        self.leads = leads if leads is not None else []


class _FakeCRMPostgreSQLSession:
    """In-memory PostgreSQL SQL-compiling session double for Company & Contact APIs."""

    def __init__(
        self,
        store: _FakeCRMStore,
        *,
        skip_prechecks: bool = False,
        fail_on_commit: Exception | None = None,
    ) -> None:
        self.store = store
        self.skip_prechecks = skip_prechecks
        self.fail_on_commit = fail_on_commit
        self.rolled_back = False
        self.committed = False
        self.executed_sql: list[str] = []
        self._pending_companies: list[Company] = []
        self._pending_contacts: list[Contact] = []
        self._company_snapshots: dict[uuid.UUID, dict[str, object]] = {}
        self._contact_snapshots: dict[uuid.UUID, dict[str, object]] = {}

    def _snapshot_company(self, company: Company) -> None:
        if company.id is not None and company.id not in self._company_snapshots:
            self._company_snapshots[company.id] = {
                "name": company.name,
                "normalized_name": company.normalized_name,
                "website": company.website,
                "domain": company.domain,
                "industry": company.industry,
                "company_size": company.company_size,
                "country": company.country,
                "city": company.city,
                "linkedin_url": company.linkedin_url,
                "description": company.description,
                "is_archived": company.is_archived,
            }

    def _snapshot_contact(self, contact: Contact) -> None:
        if contact.id is not None and contact.id not in self._contact_snapshots:
            self._contact_snapshots[contact.id] = {
                "company_id": contact.company_id,
                "full_name": contact.full_name,
                "email": contact.email,
                "phone": contact.phone,
                "job_title": contact.job_title,
                "linkedin_url": contact.linkedin_url,
                "is_primary": contact.is_primary,
                "notes": contact.notes,
                "is_archived": contact.is_archived,
            }

    def add(self, obj: object) -> None:
        now = datetime.now(timezone.utc)
        if isinstance(obj, Company):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.is_archived is None:
                obj.is_archived = False
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self._pending_companies.append(obj)
        elif isinstance(obj, Contact):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.is_primary is None:
                obj.is_primary = False
            if obj.is_archived is None:
                obj.is_archived = False
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self._pending_contacts.append(obj)
        else:
            raise AssertionError(f"Unsupported ORM add type: {type(obj)}")

    def refresh(self, obj: object) -> None:
        _ = obj

    def rollback(self) -> None:
        self.rolled_back = True
        self._pending_companies.clear()
        self._pending_contacts.clear()
        for company in self.store.companies:
            snap = self._company_snapshots.get(company.id)
            if snap is not None:
                for key, val in snap.items():
                    setattr(company, key, val)
        for contact in self.store.contacts:
            snap = self._contact_snapshots.get(contact.id)
            if snap is not None:
                for key, val in snap.items():
                    setattr(contact, key, val)

    def commit(self) -> None:
        if self.fail_on_commit is not None:
            raise self.fail_on_commit

        all_companies = list(self.store.companies) + list(self._pending_companies)
        active_domains: set[str] = set()
        for company in all_companies:
            if company.domain is not None and not company.is_archived:
                if company.domain in active_domains:
                    raise _make_pg_integrity_error("23505", "uq_companies_active_domain")
                active_domains.add(company.domain)

        all_contacts = list(self.store.contacts) + list(self._pending_contacts)
        active_emails: set[str] = set()
        active_primary_companies: set[uuid.UUID] = set()
        for contact in all_contacts:
            if contact.email is not None and not contact.is_archived:
                if contact.email in active_emails:
                    raise _make_pg_integrity_error("23505", "uq_contacts_active_email")
                active_emails.add(contact.email)
            if contact.company_id is not None and contact.is_primary and not contact.is_archived:
                if contact.company_id in active_primary_companies:
                    raise _make_pg_integrity_error(
                        "23505", "uq_contacts_active_primary_per_company"
                    )
                active_primary_companies.add(contact.company_id)

        now = datetime.now(timezone.utc)
        for company in self._pending_companies:
            company.updated_at = now
            self.store.companies.append(company)
        for contact in self._pending_contacts:
            contact.updated_at = now
            self.store.contacts.append(contact)
        self._pending_companies.clear()
        self._pending_contacts.clear()
        self._company_snapshots.clear()
        self._contact_snapshots.clear()
        self.committed = True

    def _own_company_match(self, company: Company, user_id: uuid.UUID) -> bool:
        if company.created_by_id == user_id:
            return True
        return any(
            lead.company_id == company.id
            and lead.assigned_to_id == user_id
            and not lead.is_archived
            for lead in self.store.leads
        )

    def _own_contact_match(self, contact: Contact, user_id: uuid.UUID) -> bool:
        if contact.company_id is None:
            if contact.created_by_id == user_id:
                return True
            return any(
                lead.primary_contact_id == contact.id
                and lead.assigned_to_id == user_id
                and not lead.is_archived
                for lead in self.store.leads
            )

        linked_company = next(
            (c for c in self.store.companies if c.id == contact.company_id),
            None,
        )
        if linked_company is None or not self._own_company_match(linked_company, user_id):
            return False

        if contact.created_by_id == user_id:
            return True
        return any(
            (
                lead.primary_contact_id == contact.id
                or lead.company_id == contact.company_id
            )
            and lead.assigned_to_id == user_id
            and not lead.is_archived
            for lead in self.store.leads
        )

    @staticmethod
    def _matches_ilike(value: str | None, pattern: str) -> bool:
        if value is None:
            return False
        assert pattern.startswith("%") and pattern.endswith("%")
        raw = (
            pattern[1:-1]
            .replace("\\%", "%")
            .replace("\\_", "_")
            .replace("\\\\", "\\")
            .lower()
        )
        return raw in value.lower()

    def execute(self, statement: object) -> _FakeResult:
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = dict(compiled.params)
        self.executed_sql.append(sql)

        if not isinstance(statement, Select):
            raise AssertionError(f"Unexpected SQL statement: {sql}")

        # 1. Auth join query
        if "JOIN user_sessions ON user_sessions.user_id = users.id" in sql:
            user_id = params["id_1"]
            session_id = params["id_2"]
            now = params["expires_at_1"]
            for user in self.store.users:
                if user.id != user_id or not user.is_active:
                    continue
                for session in self.store.sessions:
                    if (
                        session.id == session_id
                        and session.user_id == user.id
                        and session.revoked_at is None
                        and session.expires_at > now
                    ):
                        return _FakeResult([user])
            return _FakeResult([])

        sql_select_head = sql.split("\nWHERE", 1)[0]

        # 2. Lead primary_contact conflict check in update_contact
        if "\nFROM leads" in sql_select_head and "leads.primary_contact_id =" in sql:
            contact_id = params["primary_contact_id_1"]
            target_company_id = params["company_id_1"]
            matches = [
                lead.id
                for lead in self.store.leads
                if lead.primary_contact_id == contact_id
                and lead.company_id is not None
                and lead.company_id != target_company_id
            ]
            if "LIMIT " in sql:
                matches = matches[: int(params["param_1"])]
            return _FakeResult(matches)

        # 3. Companies queries
        if "\nFROM companies" in sql_select_head:
            # 3a. Domain pre-check
            if "SELECT companies.id \nFROM companies" in sql_select_head and "companies.domain =" in sql:
                if self.skip_prechecks:
                    return _FakeResult([])
                domain_val = params["domain_1"]
                excluded_id = params.get("id_1")
                matched = next(
                    (
                        c.id
                        for c in self.store.companies
                        if c.domain == domain_val and not c.is_archived and c.id != excluded_id
                    ),
                    None,
                )
                return _FakeResult([matched] if matched is not None else [])

            # 3b. Single company lookup (with optional OWN filter & FOR UPDATE)
            if "WHERE companies.id =" in sql:
                if "FOR UPDATE" in sql:
                    assert statement._execution_options.get("populate_existing") is True
                company_id = params["id_1"]
                scoped_user_id = params.get("created_by_id_1")
                matched = next(
                    (c for c in self.store.companies if c.id == company_id),
                    None,
                )
                if matched is not None and scoped_user_id is not None:
                    if not self._own_company_match(matched, scoped_user_id):
                        matched = None
                if matched is not None:
                    self._snapshot_company(matched)
                return _FakeResult([matched] if matched is not None else [])

            # 3c. Filtered company count or list
            filtered = list(self.store.companies)
            if "companies.created_by_id =" in sql:
                scoped_user_id = params["created_by_id_1"]
                filtered = [c for c in filtered if self._own_company_match(c, scoped_user_id)]
            if "companies.name ILIKE" in sql:
                search_pattern = params["name_1"]
                filtered = [
                    c
                    for c in filtered
                    if any(
                        self._matches_ilike(val, search_pattern)
                        for val in (
                            c.name,
                            c.normalized_name,
                            c.domain,
                            c.industry,
                            c.city,
                            c.country,
                        )
                    )
                ]
            if "companies.company_size =" in sql:
                size_val = params["company_size_1"]
                filtered = [c for c in filtered if c.company_size == size_val]
            if "industry_2" in params or (
                "companies.industry ILIKE" in sql and "companies.name ILIKE" not in sql
            ):
                ind_key = "industry_2" if "industry_2" in params else "industry_1"
                ind_pattern = params[ind_key]
                filtered = [c for c in filtered if self._matches_ilike(c.industry, ind_pattern)]
            if "country_2" in params or (
                "companies.country ILIKE" in sql and "companies.name ILIKE" not in sql
            ):
                country_key = "country_2" if "country_2" in params else "country_1"
                country_pattern = params[country_key]
                filtered = [c for c in filtered if self._matches_ilike(c.country, country_pattern)]
            if "companies.is_archived IS true" in sql:
                filtered = [c for c in filtered if c.is_archived]
            elif "companies.is_archived IS false" in sql:
                filtered = [c for c in filtered if not c.is_archived]

            if "count(" in sql.lower():
                return _FakeResult([len(filtered)])

            ordered = sorted(
                filtered,
                key=lambda c: (c.created_at, -c.id.int),
                reverse=True,
            )
            limit = int(params["param_1"])
            offset = int(params.get("param_2", 0))
            return _FakeResult(ordered[offset : offset + limit])

        # 4. Contacts queries
        if "\nFROM contacts" in sql_select_head:
            is_contact_id_only = "SELECT contacts.id \nFROM contacts" in sql_select_head
            # 4a. Email pre-check
            if is_contact_id_only and "contacts.email =" in sql:
                if self.skip_prechecks:
                    return _FakeResult([])
                email_val = params["email_1"]
                excluded_id = params.get("id_1")
                matched = next(
                    (
                        c.id
                        for c in self.store.contacts
                        if c.email == email_val and not c.is_archived and c.id != excluded_id
                    ),
                    None,
                )
                return _FakeResult([matched] if matched is not None else [])

            # 4b. Active primary pre-check
            if is_contact_id_only and "contacts.is_primary IS true" in sql:
                if self.skip_prechecks:
                    return _FakeResult([])
                company_id = params["company_id_1"]
                excluded_id = params.get("id_1")
                matched = next(
                    (
                        c.id
                        for c in self.store.contacts
                        if c.company_id == company_id
                        and c.is_primary
                        and not c.is_archived
                        and c.id != excluded_id
                    ),
                    None,
                )
                return _FakeResult([matched] if matched is not None else [])

            # 4c. Single contact lookup (with optional OWN filter & FOR UPDATE)
            if "WHERE contacts.id =" in sql:
                if "FOR UPDATE" in sql:
                    assert statement._execution_options.get("populate_existing") is True
                contact_id = params["id_1"]
                scoped_user_id = params.get("created_by_id_1")
                matched = next(
                    (c for c in self.store.contacts if c.id == contact_id),
                    None,
                )
                if matched is not None and scoped_user_id is not None:
                    if not self._own_contact_match(matched, scoped_user_id):
                        matched = None
                if matched is not None:
                    self._snapshot_contact(matched)
                return _FakeResult([matched] if matched is not None else [])

            # 4d. Filtered contact count or list
            filtered = list(self.store.contacts)
            if "contacts.created_by_id =" in sql:
                scoped_user_id = params["created_by_id_1"]
                filtered = [c for c in filtered if self._own_contact_match(c, scoped_user_id)]
            if "contacts.full_name ILIKE" in sql:
                search_pattern = params["full_name_1"]
                filtered = [
                    c
                    for c in filtered
                    if any(
                        self._matches_ilike(val, search_pattern)
                        for val in (c.full_name, c.email, c.phone, c.job_title)
                    )
                ]
            if "contacts.company_id =" in sql:
                cid = params["company_id_1"]
                filtered = [c for c in filtered if c.company_id == cid]
            if "contacts.is_primary IS true" in sql:
                filtered = [c for c in filtered if c.is_primary]
            elif "contacts.is_primary IS false" in sql:
                filtered = [c for c in filtered if not c.is_primary]
            if "contacts.is_archived IS true" in sql:
                filtered = [c for c in filtered if c.is_archived]
            elif "contacts.is_archived IS false" in sql:
                filtered = [c for c in filtered if not c.is_archived]

            if "count(" in sql.lower():
                return _FakeResult([len(filtered)])

            ordered = sorted(
                filtered,
                key=lambda c: (c.created_at, -c.id.int),
                reverse=True,
            )
            limit = int(params["param_1"])
            offset = int(params.get("param_2", 0))
            return _FakeResult(ordered[offset : offset + limit])

        raise AssertionError(f"Unhandled SQL statement: {sql}")


async def _request_asgi(
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    payload: dict[str, object] | None = None,
    query_string: str = "",
) -> tuple[int, dict[str, object]]:
    body_bytes = json.dumps(payload).encode("utf-8") if payload is not None else b""
    req_headers: list[tuple[bytes, bytes]] = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in (headers or {}).items()
    ]
    if payload is not None:
        req_headers.append((b"content-type", b"application/json"))

    scope: dict[str, object] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query_string.encode("ascii"),
        "headers": req_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    sent_body = False

    async def receive() -> dict[str, object]:
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    status_code = 500
    chunks: list[bytes] = []

    async def send(message: dict[str, object]) -> None:
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = int(message["status"])
        elif message["type"] == "http.response.body":
            chunks.append(bytes(message.get("body", b"")))

    await app(scope, receive, send)
    raw = b"".join(chunks)
    return status_code, json.loads(raw.decode("utf-8")) if raw else {}


class CompanyAndContactAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.admin = self._user(UserRole.ADMIN, "admin@aisalesflow.local")
        self.manager = self._user(UserRole.SALES_MANAGER, "manager@aisalesflow.local")
        self.exec_a = self._user(UserRole.SALES_EXECUTIVE, "execa@aisalesflow.local")
        self.exec_b = self._user(UserRole.SALES_EXECUTIVE, "execb@aisalesflow.local")

        self.sessions = {
            self.admin.id: self._session(self.admin.id),
            self.manager.id: self._session(self.manager.id),
            self.exec_a.id: self._session(self.exec_a.id),
            self.exec_b.id: self._session(self.exec_b.id),
        }
        self.store = _FakeCRMStore(
            users=[self.admin, self.manager, self.exec_a, self.exec_b],
            sessions=list(self.sessions.values()),
        )

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def _user(self, role: UserRole, email: str) -> User:
        return User(
            id=uuid.uuid4(),
            full_name=f"User {email}",
            email=email,
            password_hash="unused",
            role=role,
            is_active=True,
        )

    def _session(self, user_id: uuid.UUID) -> UserSession:
        return UserSession(
            id=uuid.uuid4(),
            user_id=user_id,
            token_family_id=uuid.uuid4(),
            refresh_token_hash="a" * 64,
            expires_at=self.now + timedelta(days=7),
        )

    def _token(self, user: User) -> str:
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            return create_access_token(user.id, self.sessions[user.id].id)

    def _call(
        self,
        method: str,
        path: str,
        *,
        user: User | None = None,
        payload: dict[str, object] | None = None,
        query: str = "",
        skip_prechecks: bool = False,
        fail_on_commit: Exception | None = None,
    ) -> tuple[int, dict[str, object], _FakeCRMPostgreSQLSession]:
        fake_db = _FakeCRMPostgreSQLSession(
            self.store,
            skip_prechecks=skip_prechecks,
            fail_on_commit=fail_on_commit,
        )

        def _override_db():
            yield fake_db

        app.dependency_overrides[get_db] = _override_db
        headers = {"Authorization": f"Bearer {self._token(user)}"} if user is not None else None
        try:
            with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
                st, body = asyncio.run(
                    _request_asgi(
                        method,
                        path,
                        headers=headers,
                        payload=payload,
                        query_string=query,
                    )
                )
        finally:
            app.dependency_overrides.pop(get_db, None)
        return st, body, fake_db

    def _seed_company(
        self,
        *,
        name: str = "Acme Corp",
        domain: str | None = "acme.com",
        created_by_id: uuid.UUID | None = None,
        is_archived: bool = False,
        industry: str | None = "Software",
        country: str | None = "USA",
        company_size: CompanySize | None = CompanySize.MEDIUM,
        created_offset_seconds: int = 0,
    ) -> Company:
        company = Company(
            id=uuid.uuid4(),
            name=name,
            normalized_name=" ".join(name.strip().split()).lower(),
            domain=domain,
            industry=industry,
            country=country,
            company_size=company_size,
            created_by_id=created_by_id or self.manager.id,
            is_archived=is_archived,
            created_at=self.now + timedelta(seconds=created_offset_seconds),
            updated_at=self.now + timedelta(seconds=created_offset_seconds),
        )
        self.store.companies.append(company)
        return company

    def _seed_contact(
        self,
        *,
        full_name: str = "Jane Doe",
        email: str | None = "jane@acme.com",
        company_id: uuid.UUID | None = None,
        is_primary: bool = False,
        created_by_id: uuid.UUID | None = None,
        is_archived: bool = False,
        job_title: str | None = "CTO",
        created_offset_seconds: int = 0,
    ) -> Contact:
        contact = Contact(
            id=uuid.uuid4(),
            company_id=company_id,
            full_name=full_name,
            email=email,
            job_title=job_title,
            is_primary=is_primary,
            created_by_id=created_by_id or self.manager.id,
            is_archived=is_archived,
            created_at=self.now + timedelta(seconds=created_offset_seconds),
            updated_at=self.now + timedelta(seconds=created_offset_seconds),
        )
        self.store.contacts.append(contact)
        return contact

    def test_authentication_and_permission_enforcement_across_endpoints(self) -> None:
        company = self._seed_company(created_by_id=self.exec_a.id)
        contact = self._seed_contact(company_id=company.id, created_by_id=self.exec_a.id)

        endpoints = [
            ("POST", "/api/v1/companies", {"name": "NewCo"}),
            ("GET", "/api/v1/companies", None),
            ("GET", f"/api/v1/companies/{company.id}", None),
            ("PATCH", f"/api/v1/companies/{company.id}", {"name": "Updated"}),
            ("PATCH", f"/api/v1/companies/{company.id}/archive", None),
            ("POST", "/api/v1/contacts", {"full_name": "Bob"}),
            ("GET", "/api/v1/contacts", None),
            ("GET", f"/api/v1/contacts/{contact.id}", None),
            ("PATCH", f"/api/v1/contacts/{contact.id}", {"full_name": "Bob Updated"}),
            ("PATCH", f"/api/v1/contacts/{contact.id}/archive", None),
        ]
        for method, path, payload in endpoints:
            st, _, _ = self._call(method, path, user=None, payload=payload)
            self.assertEqual(st, status.HTTP_401_UNAUTHORIZED)

        # Sales Executive lacks archive permissions -> 403
        st_comp_arch, _, _ = self._call(
            "PATCH", f"/api/v1/companies/{company.id}/archive", user=self.exec_a
        )
        self.assertEqual(st_comp_arch, status.HTTP_403_FORBIDDEN)

        st_cont_arch, _, _ = self._call(
            "PATCH", f"/api/v1/contacts/{contact.id}/archive", user=self.exec_a
        )
        self.assertEqual(st_cont_arch, status.HTTP_403_FORBIDDEN)

        # Dynamic Option B override granting only CONTACTS_READ with OWN scope rejects create with 403
        custom_ctx = AccessContext(
            user=self.exec_a,
            permissions={Permission.CONTACTS_READ: AccessScope.OWN},
        )
        app.dependency_overrides[get_access_context] = lambda: custom_ctx
        st_custom, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.exec_a,
            payload={"full_name": "Blocked"},
        )
        self.assertEqual(st_custom, status.HTTP_403_FORBIDDEN)

    def test_company_create_normalize_duplicate_domain_update_and_archive(self) -> None:
        st, created, _ = self._call(
            "POST",
            "/api/v1/companies",
            user=self.exec_a,
            payload={
                "name": "  Acme   Labs  ",
                "website": "https://acme.example.com",
                "domain": "  ACME.EXAMPLE.COM ",
                "industry": "  FinTech ",
                "company_size": "startup",
                "country": " USA ",
                "city": " Austin ",
                "linkedin_url": "https://www.linkedin.com/company/acme-labs",
                "description": "  Building payments  ",
            },
        )
        self.assertEqual(st, status.HTTP_201_CREATED)
        self.assertEqual(created["name"], "Acme   Labs")
        self.assertEqual(created["normalized_name"], "acme labs")
        self.assertEqual(created["domain"], "acme.example.com")
        self.assertEqual(created["created_by_id"], str(self.exec_a.id))
        self.assertFalse(created["is_archived"])
        company_id = uuid.UUID(str(created["id"]))

        # Duplicate active domain -> 409
        st_dup, _, _ = self._call(
            "POST",
            "/api/v1/companies",
            user=self.manager,
            payload={"name": "Another Acme", "domain": "acme.example.com"},
        )
        self.assertEqual(st_dup, status.HTTP_409_CONFLICT)

        # Retrieve & update company (recomputes normalized_name, clears description)
        st_get, fetched, _ = self._call(
            "GET", f"/api/v1/companies/{company_id}", user=self.exec_a
        )
        self.assertEqual(st_get, status.HTTP_200_OK)
        self.assertEqual(fetched["id"], str(company_id))

        st_upd, updated, _ = self._call(
            "PATCH",
            f"/api/v1/companies/{company_id}",
            user=self.exec_a,
            payload={"name": "Acme   Global", "description": ""},
        )
        self.assertEqual(st_upd, status.HTTP_200_OK)
        self.assertEqual(updated["normalized_name"], "acme global")
        self.assertIsNone(updated["description"])

        # Seed a linked contact and lead to verify archive preserves relationships
        linked_contact = self._seed_contact(company_id=company_id, created_by_id=self.exec_a.id)
        linked_lead = Lead(
            id=uuid.uuid4(),
            title="Acme Deal",
            company_id=company_id,
            primary_contact_id=linked_contact.id,
            created_by_id=self.manager.id,
        )
        self.store.leads.append(linked_lead)

        # Manager archives company -> 200 and preserves linked contact/lead
        st_arch, archived, _ = self._call(
            "PATCH", f"/api/v1/companies/{company_id}/archive", user=self.manager
        )
        self.assertEqual(st_arch, status.HTTP_200_OK)
        self.assertTrue(archived["is_archived"])
        self.assertEqual(linked_contact.company_id, company_id)
        self.assertEqual(linked_lead.company_id, company_id)

        # Idempotent re-archive
        st_arch2, archived2, _ = self._call(
            "PATCH", f"/api/v1/companies/{company_id}/archive", user=self.admin
        )
        self.assertEqual(st_arch2, status.HTTP_200_OK)
        self.assertTrue(archived2["is_archived"])

        # Standard update on archived company -> 409
        st_upd_arch, _, _ = self._call(
            "PATCH",
            f"/api/v1/companies/{company_id}",
            user=self.manager,
            payload={"city": "Dallas"},
        )
        self.assertEqual(st_upd_arch, status.HTTP_409_CONFLICT)

        # Archived company's domain can now be reused by a new active company
        st_reuse, reused, _ = self._call(
            "POST",
            "/api/v1/companies",
            user=self.manager,
            payload={"name": "Acme Two", "domain": "acme.example.com"},
        )
        self.assertEqual(st_reuse, status.HTTP_201_CREATED)
        self.assertEqual(reused["domain"], "acme.example.com")

        # Updating an active company's domain to another active company's domain -> 409
        other_active = self._seed_company(name="Beta Labs", domain="beta.example.com")
        st_patch_dup, _, _ = self._call(
            "PATCH",
            f"/api/v1/companies/{other_active.id}",
            user=self.manager,
            payload={"domain": "acme.example.com"},
        )
        self.assertEqual(st_patch_dup, status.HTTP_409_CONFLICT)

    def test_company_list_pagination_search_escaping_and_filters(self) -> None:
        self._seed_company(
            name="100%_Alpha",
            domain="alpha.io",
            industry="AI Software",
            country="India",
            company_size=CompanySize.STARTUP,
            created_offset_seconds=1,
        )
        self._seed_company(
            name="Beta Cloud",
            domain="beta.io",
            industry="Cloud",
            country="India",
            company_size=CompanySize.ENTERPRISE,
            created_offset_seconds=2,
        )
        self._seed_company(
            name="Gamma Archived",
            domain="gamma.io",
            industry="AI Software",
            country="India",
            is_archived=True,
            created_offset_seconds=3,
        )

        # Wildcard search matches literal 100%_ without matching Beta Cloud
        st_s, body_s, _ = self._call(
            "GET",
            "/api/v1/companies",
            user=self.manager,
            query="search=100%25_",
        )
        self.assertEqual(st_s, status.HTTP_200_OK)
        self.assertEqual(body_s["total"], 1)
        self.assertEqual(body_s["items"][0]["name"], "100%_Alpha")

        # Default excludes archived; pagination works cleanly
        st_p1, body_p1, _ = self._call(
            "GET",
            "/api/v1/companies",
            user=self.manager,
            query="page=1&page_size=1&country=India",
        )
        self.assertEqual(st_p1, status.HTTP_200_OK)
        self.assertEqual(body_p1["total"], 2)
        self.assertEqual(body_p1["total_pages"], 2)
        self.assertEqual(body_p1["items"][0]["name"], "Beta Cloud")

        # Filter archived & company_size
        st_arch, body_arch, _ = self._call(
            "GET",
            "/api/v1/companies",
            user=self.manager,
            query="is_archived=true",
        )
        self.assertEqual(st_arch, status.HTTP_200_OK)
        self.assertEqual(body_arch["total"], 1)
        self.assertEqual(body_arch["items"][0]["name"], "Gamma Archived")

        st_size, body_size, _ = self._call(
            "GET",
            "/api/v1/companies",
            user=self.manager,
            query="company_size=startup",
        )
        self.assertEqual(st_size, status.HTTP_200_OK)
        self.assertEqual(body_size["total"], 1)

    def test_contact_crud_email_uniqueness_primary_rule_and_company_validation(self) -> None:
        company = self._seed_company(created_by_id=self.manager.id)
        archived_company = self._seed_company(
            name="Old Co", domain="old.io", is_archived=True, created_by_id=self.manager.id
        )

        # Standalone primary contact rejected at schema validation -> 422
        st_bad_primary, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={"full_name": "Solo Lead", "is_primary": True},
        )
        self.assertEqual(st_bad_primary, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Nonexistent or archived company -> 404 / 409
        st_missing_comp, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={"full_name": "A", "company_id": str(uuid.uuid4())},
        )
        self.assertEqual(st_missing_comp, status.HTTP_404_NOT_FOUND)

        st_arch_comp, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={"full_name": "A", "company_id": str(archived_company.id)},
        )
        self.assertEqual(st_arch_comp, status.HTTP_409_CONFLICT)

        # Create primary contact with email normalization
        st1, c1, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={
                "company_id": str(company.id),
                "full_name": "  Alice Smith ",
                "email": "  ALICE@Acme.COM ",
                "phone": " +1 (555) 123-4567 ",
                "is_primary": True,
                "linkedin_url": "https://linkedin.com/in/alice-smith",
            },
        )
        self.assertEqual(st1, status.HTTP_201_CREATED)
        self.assertEqual(c1["email"], "alice@acme.com")
        self.assertTrue(c1["is_primary"])
        c1_id = uuid.UUID(str(c1["id"]))

        # Duplicate active email -> 409
        st_dup_email, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={"full_name": "Alice Two", "email": "alice@acme.com"},
        )
        self.assertEqual(st_dup_email, status.HTTP_409_CONFLICT)

        # Second active primary contact for same company -> 409
        st_dup_prim, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={
                "company_id": str(company.id),
                "full_name": "Bob Second",
                "email": "bob@acme.com",
                "is_primary": True,
            },
        )
        self.assertEqual(st_dup_prim, status.HTTP_409_CONFLICT)

        # Create non-primary contact then try promoting -> 409 until c1 is archived
        st2, c2, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={
                "company_id": str(company.id),
                "full_name": "Bob Second",
                "email": "bob@acme.com",
                "is_primary": False,
            },
        )
        self.assertEqual(st2, status.HTTP_201_CREATED)
        c2_id = uuid.UUID(str(c2["id"]))

        st_prom_fail, _, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{c2_id}",
            user=self.manager,
            payload={"is_primary": True},
        )
        self.assertEqual(st_prom_fail, status.HTTP_409_CONFLICT)

        # Removing company_id on an active primary contact -> 400
        st_detach_prim, _, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{c1_id}",
            user=self.manager,
            payload={"company_id": None},
        )
        self.assertEqual(st_detach_prim, status.HTTP_400_BAD_REQUEST)

        # Archive c1 -> frees both primary slot and email, while keeping lead integrity
        linked_lead = Lead(
            id=uuid.uuid4(),
            title="Alice Lead",
            company_id=company.id,
            primary_contact_id=c1_id,
            created_by_id=self.manager.id,
        )
        self.store.leads.append(linked_lead)

        st_arch, arch_c1, _ = self._call(
            "PATCH", f"/api/v1/contacts/{c1_id}/archive", user=self.manager
        )
        self.assertEqual(st_arch, status.HTTP_200_OK)
        self.assertTrue(arch_c1["is_archived"])
        self.assertEqual(linked_lead.primary_contact_id, c1_id)

        # Contact archive called twice remains idempotent
        st_arch_again, arch_c1_again, _ = self._call(
            "PATCH", f"/api/v1/contacts/{c1_id}/archive", user=self.admin
        )
        self.assertEqual(st_arch_again, status.HTTP_200_OK)
        self.assertTrue(arch_c1_again["is_archived"])

        # Archived contact cannot be updated -> 409
        st_upd_arch, _, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{c1_id}",
            user=self.manager,
            payload={"job_title": "Advisor"},
        )
        self.assertEqual(st_upd_arch, status.HTTP_409_CONFLICT)

        # Now c2 can be promoted to primary -> 200
        st_prom_ok, prom_c2, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{c2_id}",
            user=self.manager,
            payload={"is_primary": True},
        )
        self.assertEqual(st_prom_ok, status.HTTP_200_OK)
        self.assertTrue(prom_c2["is_primary"])

        # Updating contact email to another active contact's email -> 409
        c3 = self._seed_contact(
            full_name="Carol Third",
            email="carol@acme.com",
            company_id=company.id,
        )
        st_patch_email_dup, _, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{c3.id}",
            user=self.manager,
            payload={"email": "bob@acme.com"},
        )
        self.assertEqual(st_patch_email_dup, status.HTTP_409_CONFLICT)

        # Reassigning contact referenced by a lead to a conflicting company -> 409
        other_company = self._seed_company(name="Other Co", domain="other.io")
        lead_for_c2 = Lead(
            id=uuid.uuid4(),
            title="Bob Lead",
            company_id=company.id,
            primary_contact_id=c2_id,
            created_by_id=self.manager.id,
        )
        self.store.leads.append(lead_for_c2)
        st_conflict, _, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{c2_id}",
            user=self.manager,
            payload={"company_id": str(other_company.id)},
        )
        self.assertEqual(st_conflict, status.HTTP_409_CONFLICT)

    def test_reassigning_contact_with_multiple_conflicting_leads_returns_409(self) -> None:
        company_a = self._seed_company(name="Company A", domain="compa.io")
        company_b = self._seed_company(name="Company B", domain="compb.io")
        contact_c = self._seed_contact(
            full_name="Contact C",
            email="c@compa.io",
            company_id=company_a.id,
            created_by_id=self.manager.id,
        )
        for idx in range(2):
            self.store.leads.append(
                Lead(
                    id=uuid.uuid4(),
                    title=f"Lead {idx + 1}",
                    company_id=company_a.id,
                    primary_contact_id=contact_c.id,
                    created_by_id=self.manager.id,
                )
            )

        st, body, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{contact_c.id}",
            user=self.manager,
            payload={"company_id": str(company_b.id)},
        )
        self.assertEqual(st, status.HTTP_409_CONFLICT)
        self.assertIn("conflicts", str(body["detail"]).lower())
        self.assertEqual(contact_c.company_id, company_a.id)

    def test_contact_list_search_and_filters(self) -> None:
        comp1 = self._seed_company(name="C1", domain="c1.io")
        comp2 = self._seed_company(name="C2", domain="c2.io")
        self._seed_contact(
            full_name="Sam_50% Dev",
            email="sam@c1.io",
            company_id=comp1.id,
            is_primary=True,
            created_offset_seconds=1,
        )
        self._seed_contact(
            full_name="Nina PM",
            email="nina@c2.io",
            company_id=comp2.id,
            is_primary=False,
            created_offset_seconds=2,
        )
        self._seed_contact(
            full_name="Owen QA",
            email="owen@c2.io",
            company_id=comp2.id,
            is_primary=False,
            created_offset_seconds=3,
        )
        self._seed_contact(
            full_name="Archived Contact",
            email="old@c1.io",
            company_id=comp1.id,
            is_archived=True,
            created_offset_seconds=4,
        )

        st_wild, body_wild, _ = self._call(
            "GET", "/api/v1/contacts", user=self.manager, query="search=50%25"
        )
        self.assertEqual(st_wild, status.HTTP_200_OK)
        self.assertEqual(body_wild["total"], 1)
        self.assertEqual(body_wild["items"][0]["email"], "sam@c1.io")

        st_filt, body_filt, _ = self._call(
            "GET",
            "/api/v1/contacts",
            user=self.manager,
            query=f"company_id={comp1.id}&is_primary=true",
        )
        self.assertEqual(st_filt, status.HTTP_200_OK)
        self.assertEqual(body_filt["total"], 1)
        self.assertEqual(body_filt["items"][0]["full_name"], "Sam_50% Dev")

        # Page 2 pagination over active contacts (3 active total, page_size=2 -> 1 on page 2)
        st_p2, body_p2, _ = self._call(
            "GET",
            "/api/v1/contacts",
            user=self.manager,
            query="page=2&page_size=2",
        )
        self.assertEqual(st_p2, status.HTTP_200_OK)
        self.assertEqual(body_p2["total"], 3)
        self.assertEqual(body_p2["total_pages"], 2)
        self.assertEqual(len(body_p2["items"]), 1)
        self.assertEqual(body_p2["items"][0]["full_name"], "Sam_50% Dev")

        # Filter is_archived=true
        st_arch, body_arch, _ = self._call(
            "GET",
            "/api/v1/contacts",
            user=self.manager,
            query="is_archived=true",
        )
        self.assertEqual(st_arch, status.HTTP_200_OK)
        self.assertEqual(body_arch["total"], 1)
        self.assertEqual(body_arch["items"][0]["full_name"], "Archived Contact")

        # Filter is_primary=false
        st_nonprim, body_nonprim, _ = self._call(
            "GET",
            "/api/v1/contacts",
            user=self.manager,
            query="is_primary=false",
        )
        self.assertEqual(st_nonprim, status.HTTP_200_OK)
        self.assertEqual(body_nonprim["total"], 2)
        self.assertEqual(
            {item["full_name"] for item in body_nonprim["items"]},
            {"Nina PM", "Owen QA"},
        )

    def test_own_versus_all_visibility_and_anti_bypass_policy(self) -> None:
        comp_a = self._seed_company(name="ExecA Co", domain="execa.io", created_by_id=self.exec_a.id)
        comp_b = self._seed_company(name="ExecB Co", domain="execb.io", created_by_id=self.exec_b.id)
        comp_mgr = self._seed_company(name="Mgr Co", domain="mgr.io", created_by_id=self.manager.id)
        comp_arch_lead = self._seed_company(
            name="Arch Lead Co", domain="archlead.io", created_by_id=self.manager.id
        )

        # Assign an active lead on comp_mgr to exec_a, and only an archived lead on comp_arch_lead
        self.store.leads.append(
            Lead(
                id=uuid.uuid4(),
                title="Assigned Mgr Deal",
                company_id=comp_mgr.id,
                assigned_to_id=self.exec_a.id,
                created_by_id=self.manager.id,
                is_archived=False,
            )
        )
        self.store.leads.append(
            Lead(
                id=uuid.uuid4(),
                title="Archived Assigned Deal",
                company_id=comp_arch_lead.id,
                assigned_to_id=self.exec_a.id,
                created_by_id=self.manager.id,
                is_archived=True,
            )
        )

        contact_a = self._seed_contact(
            full_name="A Contact", email="a@execa.io", company_id=comp_a.id, created_by_id=self.exec_a.id
        )
        contact_b = self._seed_contact(
            full_name="B Contact", email="b@execb.io", company_id=comp_b.id, created_by_id=self.exec_b.id
        )
        contact_mgr = self._seed_contact(
            full_name="Mgr Contact", email="m@mgr.io", company_id=comp_mgr.id, created_by_id=self.manager.id
        )
        # Even if a contact is authored by exec_a, if linked to inaccessible comp_b it is blocked
        contact_cross = self._seed_contact(
            full_name="Cross Contact", email="x@execb.io", company_id=comp_b.id, created_by_id=self.exec_a.id
        )
        contact_solo_b = self._seed_contact(
            full_name="Solo B", email="solob@example.io", company_id=None, created_by_id=self.exec_b.id
        )
        contact_solo_assigned = self._seed_contact(
            full_name="Solo Lead", email="sololead@example.io", company_id=None, created_by_id=self.manager.id
        )
        self.store.leads.append(
            Lead(
                id=uuid.uuid4(),
                title="Standalone Contact Lead",
                company_id=None,
                primary_contact_id=contact_solo_assigned.id,
                assigned_to_id=self.exec_a.id,
                created_by_id=self.manager.id,
                is_archived=False,
            )
        )

        # exec_a sees comp_a (created) + comp_mgr (active assigned lead), NOT comp_b or comp_arch_lead
        st_list_c, list_c, _ = self._call("GET", "/api/v1/companies", user=self.exec_a)
        self.assertEqual(st_list_c, status.HTTP_200_OK)
        self.assertEqual(
            {item["id"] for item in list_c["items"]},
            {str(comp_a.id), str(comp_mgr.id)},
        )
        st_get_b, _, _ = self._call("GET", f"/api/v1/companies/{comp_b.id}", user=self.exec_a)
        self.assertEqual(st_get_b, status.HTTP_404_NOT_FOUND)
        st_upd_b, _, _ = self._call(
            "PATCH", f"/api/v1/companies/{comp_b.id}", user=self.exec_a, payload={"city": "LA"}
        )
        self.assertEqual(st_upd_b, status.HTTP_404_NOT_FOUND)

        # exec_a cannot attach a new or existing contact to comp_b -> 404 (no leak)
        st_link_new, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.exec_a,
            payload={"full_name": "Bypass", "company_id": str(comp_b.id)},
        )
        self.assertEqual(st_link_new, status.HTTP_404_NOT_FOUND)

        solo_a = self._seed_contact(
            full_name="Solo A", email="soloa@example.io", company_id=None, created_by_id=self.exec_a.id
        )
        st_link_upd, _, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{solo_a.id}",
            user=self.exec_a,
            payload={"company_id": str(comp_b.id)},
        )
        self.assertEqual(st_link_upd, status.HTTP_404_NOT_FOUND)

        # exec_a sees contact_a, contact_mgr (via active assigned lead on comp_mgr), solo_a,
        # and contact_solo_assigned (via active assigned lead on primary_contact_id);
        # blocked from contact_b, contact_solo_b, and contact_cross
        st_list_ct, list_ct, _ = self._call("GET", "/api/v1/contacts", user=self.exec_a)
        self.assertEqual(st_list_ct, status.HTTP_200_OK)
        self.assertEqual(
            {item["id"] for item in list_ct["items"]},
            {
                str(contact_a.id),
                str(contact_mgr.id),
                str(solo_a.id),
                str(contact_solo_assigned.id),
            },
        )
        # Filtering /contacts?company_id=<inaccessible> returns 0 items (no company bypass)
        st_filt_b, filt_b, _ = self._call(
            "GET",
            "/api/v1/contacts",
            user=self.exec_a,
            query=f"company_id={comp_b.id}",
        )
        self.assertEqual(st_filt_b, status.HTTP_200_OK)
        self.assertEqual(filt_b["total"], 0)
        for hidden_id in (contact_b.id, contact_solo_b.id, contact_cross.id):
            st_hidden, _, _ = self._call("GET", f"/api/v1/contacts/{hidden_id}", user=self.exec_a)
            self.assertEqual(st_hidden, status.HTTP_404_NOT_FOUND)

        # Manager (ALL scope) sees all 4 companies & all 7 contacts
        _, mgr_companies, _ = self._call("GET", "/api/v1/companies", user=self.manager)
        self.assertEqual(mgr_companies["total"], 4)
        _, mgr_contacts, _ = self._call("GET", "/api/v1/contacts", user=self.manager)
        self.assertEqual(mgr_contacts["total"], 7)

    def test_protected_fields_and_input_validation_rejected_with_422(self) -> None:
        company = self._seed_company(created_by_id=self.manager.id)
        contact = self._seed_contact(company_id=company.id, created_by_id=self.manager.id)

        for bad_field in ("id", "created_by_id", "normalized_name", "is_archived", "created_at"):
            st_c, _, _ = self._call(
                "POST",
                "/api/v1/companies",
                user=self.manager,
                payload={"name": "Valid", bad_field: "tamper"},
            )
            self.assertEqual(st_c, status.HTTP_422_UNPROCESSABLE_CONTENT)

        for bad_field in ("id", "created_by_id", "is_archived", "created_at"):
            st_ct, _, _ = self._call(
                "POST",
                "/api/v1/contacts",
                user=self.manager,
                payload={"full_name": "Valid", bad_field: "tamper"},
            )
            self.assertEqual(st_ct, status.HTTP_422_UNPROCESSABLE_CONTENT)

        invalid_company_payloads = [
            {"name": "   "},
            {"name": "Valid", "domain": "https://not-a-bare-domain.com"},
            {"name": "Valid", "website": "ftp://unsupported.com"},
            {"name": "Valid", "website": "https://acme.com/path with spaces"},
            {"name": "Valid", "website": "https://acme.com/path\nnewline"},
            {"name": "Valid", "website": "https://acme.com/path\ttab"},
            {"name": "Valid", "linkedin_url": "https://example.com/company/x"},
            {"name": "Valid", "linkedin_url": "https://www.linkedin.com/company/a b"},
        ]
        for payload in invalid_company_payloads:
            st, _, _ = self._call(
                "POST", "/api/v1/companies", user=self.manager, payload=payload
            )
            self.assertEqual(st, status.HTTP_422_UNPROCESSABLE_CONTENT)

        invalid_contact_payloads = [
            {"full_name": "   "},
            {"full_name": "Valid", "email": "not-an-email"},
            {"full_name": "Valid", "phone": "abc"},
            {"full_name": "Valid", "linkedin_url": "https://evil.com/in/me"},
            {"full_name": "Valid", "linkedin_url": "https://www.linkedin.com/in/jane\tdoe"},
        ]
        for payload in invalid_contact_payloads:
            st, _, _ = self._call(
                "POST", "/api/v1/contacts", user=self.manager, payload=payload
            )
            self.assertEqual(st, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Focused URL validator regression checks
        self.assertEqual(
            normalize_and_validate_url(
                "  https://acme.com/about?ref=crm&tab=1  ",
                field_name="Website",
                max_length=255,
            ),
            "https://acme.com/about?ref=crm&tab=1",
        )
        for bad_url in (
            "https://acme.com/path with spaces",
            "https://acme.com/path\nwith-newline",
            "https://acme.com/path\twith-tab",
            "https://acme.com/ctrl\x00char",
        ):
            with self.assertRaises(ValueError):
                normalize_and_validate_url(bad_url, field_name="Website", max_length=255)

        # Empty PATCH or setting required fields to null -> 422
        st_empty, _, _ = self._call(
            "PATCH", f"/api/v1/companies/{company.id}", user=self.manager, payload={}
        )
        self.assertEqual(st_empty, status.HTTP_422_UNPROCESSABLE_CONTENT)
        st_null_name, _, _ = self._call(
            "PATCH",
            f"/api/v1/companies/{company.id}",
            user=self.manager,
            payload={"name": None},
        )
        self.assertEqual(st_null_name, status.HTTP_422_UNPROCESSABLE_CONTENT)
        st_null_primary, _, _ = self._call(
            "PATCH",
            f"/api/v1/contacts/{contact.id}",
            user=self.manager,
            payload={"is_primary": None},
        )
        self.assertEqual(st_null_primary, status.HTTP_422_UNPROCESSABLE_CONTENT)

    def test_custom_scope_companies_read_all_contacts_own_enforces_consistent_linking(self) -> None:
        own_company = self._seed_company(
            name="Own Co", domain="ownco.io", created_by_id=self.exec_a.id
        )
        unowned_company = self._seed_company(
            name="Other Co", domain="otherco.io", created_by_id=self.manager.id
        )
        custom_ctx = AccessContext(
            user=self.exec_a,
            permissions={
                Permission.COMPANIES_READ: AccessScope.ALL,
                Permission.CONTACTS_CREATE: AccessScope.OWN,
                Permission.CONTACTS_READ: AccessScope.OWN,
            },
        )
        app.dependency_overrides[get_access_context] = lambda: custom_ctx

        # Cannot link a contact to unowned_company even when COMPANIES_READ is ALL
        st_blocked, _, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.exec_a,
            payload={"full_name": "Blocked Link", "company_id": str(unowned_company.id)},
        )
        self.assertEqual(st_blocked, status.HTTP_404_NOT_FOUND)

        # Can link to own_company and subsequently read the created contact back
        st_ok, created, _ = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.exec_a,
            payload={"full_name": "Allowed Link", "company_id": str(own_company.id)},
        )
        self.assertEqual(st_ok, status.HTTP_201_CREATED)

        st_get, fetched, _ = self._call(
            "GET",
            f"/api/v1/contacts/{created['id']}",
            user=self.exec_a,
        )
        self.assertEqual(st_get, status.HTTP_200_OK)
        self.assertEqual(fetched["id"], created["id"])

    def test_database_integrity_error_race_mapping_and_rollback(self) -> None:
        company = self._seed_company(domain="race.io", created_by_id=self.manager.id)
        self._seed_contact(
            company_id=company.id,
            email="race@race.io",
            is_primary=True,
            created_by_id=self.manager.id,
        )

        # Simulated DB race on domain -> 409 and rollback
        st_dom, _, db_dom = self._call(
            "POST",
            "/api/v1/companies",
            user=self.manager,
            payload={"name": "Race Co", "domain": "race.io"},
            skip_prechecks=True,
        )
        self.assertEqual(st_dom, status.HTTP_409_CONFLICT)
        self.assertTrue(db_dom.rolled_back)

        # Simulated DB race on contact email -> 409 and rollback
        st_em, _, db_em = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={"full_name": "Race Person", "email": "race@race.io"},
            skip_prechecks=True,
        )
        self.assertEqual(st_em, status.HTTP_409_CONFLICT)
        self.assertTrue(db_em.rolled_back)

        # Simulated DB race on primary contact per company -> 409 and rollback
        st_pr, _, db_pr = self._call(
            "POST",
            "/api/v1/contacts",
            user=self.manager,
            payload={
                "full_name": "Race Primary",
                "company_id": str(company.id),
                "is_primary": True,
            },
            skip_prechecks=True,
        )
        self.assertEqual(st_pr, status.HTTP_409_CONFLICT)
        self.assertTrue(db_pr.rolled_back)

        # Service-level checks: IntegrityError on unrelated constraint rolls back & re-raises
        ctx = AccessContext(
            user=self.manager,
            permissions={
                Permission.COMPANIES_CREATE: AccessScope.ALL,
                Permission.CONTACTS_CREATE: AccessScope.ALL,
            },
        )
        fake_comp_err_db = _FakeCRMPostgreSQLSession(
            self.store,
            fail_on_commit=_make_pg_integrity_error("23503", "fk_companies_created_by_id_users"),
        )
        with self.assertRaises(IntegrityError):
            create_company(
                fake_comp_err_db,
                CompanyCreateRequest(name="Err Co", domain="unique-ok.io"),
                ctx,
            )
        self.assertTrue(fake_comp_err_db.rolled_back)

        fake_cont_err_db = _FakeCRMPostgreSQLSession(
            self.store,
            fail_on_commit=_make_pg_integrity_error("23505", "some_unrelated_unique_idx"),
        )
        with self.assertRaises(IntegrityError):
            create_contact(
                fake_cont_err_db,
                ContactCreateRequest(full_name="Err Contact", email="ok@race.io"),
                ctx,
            )
        self.assertTrue(fake_cont_err_db.rolled_back)

        # Direct service domain exceptions on race
        race_db = _FakeCRMPostgreSQLSession(self.store, skip_prechecks=True)
        with self.assertRaises(DuplicateCompanyDomainError):
            create_company(race_db, CompanyCreateRequest(name="D", domain="race.io"), ctx)
        with self.assertRaises(DuplicateContactEmailError):
            create_contact(
                race_db, ContactCreateRequest(full_name="E", email="race@race.io"), ctx
            )
        with self.assertRaises(DuplicatePrimaryContactError):
            create_contact(
                race_db,
                ContactCreateRequest(full_name="P", company_id=company.id, is_primary=True),
                ctx,
            )

    def test_openapi_routes_registered(self) -> None:
        spec = app.openapi()
        paths = spec["paths"]
        self.assertIn("/api/v1/companies", paths)
        self.assertIn("post", paths["/api/v1/companies"])
        self.assertIn("get", paths["/api/v1/companies"])
        self.assertIn("/api/v1/companies/{company_id}", paths)
        self.assertIn("get", paths["/api/v1/companies/{company_id}"])
        self.assertIn("patch", paths["/api/v1/companies/{company_id}"])
        self.assertIn("/api/v1/companies/{company_id}/archive", paths)
        self.assertIn("patch", paths["/api/v1/companies/{company_id}/archive"])

        self.assertIn("/api/v1/contacts", paths)
        self.assertIn("post", paths["/api/v1/contacts"])
        self.assertIn("get", paths["/api/v1/contacts"])
        self.assertIn("/api/v1/contacts/{contact_id}", paths)
        self.assertIn("get", paths["/api/v1/contacts/{contact_id}"])
        self.assertIn("patch", paths["/api/v1/contacts/{contact_id}"])
        self.assertIn("/api/v1/contacts/{contact_id}/archive", paths)
        self.assertIn("patch", paths["/api/v1/contacts/{contact_id}/archive"])


if __name__ == "__main__":
    unittest.main()
