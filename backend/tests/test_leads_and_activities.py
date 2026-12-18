import asyncio
import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from fastapi import status
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql.selectable import Select

from app.core.config import settings
from app.core.enums import (
    LeadActivityType,
    LeadPriority,
    LeadSource,
    LeadStatus,
)
from app.core.permissions import AccessContext, AccessScope, Permission
from app.core.security import create_access_token
from app.db.database import get_db
from app.main import app
from app.modules.auth.dependencies import get_access_context
from app.modules.auth.models import UserSession
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.leads.models import Lead, LeadActivity
from app.modules.leads.schemas import LeadActivityCreateRequest
from app.modules.leads.service import create_lead_activity
from app.modules.users.models import User, UserRole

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


class _FakeLeadStore:
    def __init__(
        self,
        users: list[User],
        sessions: list[UserSession],
        companies: list[Company] | None = None,
        contacts: list[Contact] | None = None,
        leads: list[Lead] | None = None,
        activities: list[LeadActivity] | None = None,
    ) -> None:
        self.users = users
        self.sessions = sessions
        self.companies = companies if companies is not None else []
        self.contacts = contacts if contacts is not None else []
        self.leads = leads if leads is not None else []
        self.activities = activities if activities is not None else []


class _FakeLeadsPostgreSQLSession:
    """In-memory PostgreSQL SQL-compiling session double for Lead & LeadActivity APIs."""

    def __init__(
        self,
        store: _FakeLeadStore,
        *,
        fail_on_commit: Exception | None = None,
    ) -> None:
        self.store = store
        self.fail_on_commit = fail_on_commit
        self.rolled_back = False
        self.committed = False
        self._pending_leads: list[Lead] = []
        self._pending_activities: list[LeadActivity] = []
        self._lead_snapshots: dict[uuid.UUID, dict[str, object]] = {}

    def _snapshot_lead(self, lead: Lead) -> None:
        if lead.id is not None and lead.id not in self._lead_snapshots:
            self._lead_snapshots[lead.id] = {
                "title": lead.title,
                "description": lead.description,
                "company_id": lead.company_id,
                "primary_contact_id": lead.primary_contact_id,
                "status": lead.status,
                "priority": lead.priority,
                "source": lead.source,
                "estimated_budget": lead.estimated_budget,
                "currency": lead.currency,
                "assigned_to_id": lead.assigned_to_id,
                "last_activity_at": lead.last_activity_at,
                "next_follow_up_at": lead.next_follow_up_at,
                "close_reason": lead.close_reason,
                "closed_at": lead.closed_at,
                "is_archived": lead.is_archived,
            }

    def add(self, obj: object) -> None:
        now = datetime.now(timezone.utc)
        if isinstance(obj, Lead):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.status is None:
                obj.status = LeadStatus.NEW
            if obj.priority is None:
                obj.priority = LeadPriority.MEDIUM
            if obj.source is None:
                obj.source = LeadSource.OTHER
            if obj.currency is None:
                obj.currency = "USD"
            if obj.is_archived is None:
                obj.is_archived = False
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self._pending_leads.append(obj)
        elif isinstance(obj, LeadActivity):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.occurred_at is None:
                obj.occurred_at = now
            if obj.created_at is None:
                obj.created_at = now
            self._pending_activities.append(obj)
        else:
            raise AssertionError(f"Unsupported ORM add type: {type(obj)}")

    def flush(self) -> None:
        for lead in self._pending_leads:
            if lead.id is None:
                lead.id = uuid.uuid4()

    def refresh(self, obj: object) -> None:
        _ = obj

    def rollback(self) -> None:
        self.rolled_back = True
        self._pending_leads.clear()
        self._pending_activities.clear()
        for lead in self.store.leads:
            snap = self._lead_snapshots.get(lead.id)
            if snap is not None:
                for key, val in snap.items():
                    setattr(lead, key, val)

    def commit(self) -> None:
        if self.fail_on_commit is not None:
            raise self.fail_on_commit
        now = datetime.now(timezone.utc)
        for lead in self._pending_leads:
            lead.updated_at = now
            self.store.leads.append(lead)
        for activity in self._pending_activities:
            self.store.activities.append(activity)
        self._pending_leads.clear()
        self._pending_activities.clear()
        self._lead_snapshots.clear()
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
    def _own_lead_match(lead: Lead, user_id: uuid.UUID) -> bool:
        return lead.created_by_id == user_id or lead.assigned_to_id == user_id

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

        sql_head = sql.split("\nWHERE", 1)[0]

        # 2. Target user lookup in assign_lead / create_lead
        if "\nFROM users" in sql_head and "users.id =" in sql:
            if "FOR UPDATE" in sql:
                assert statement._execution_options.get("populate_existing") is True
            uid = params["id_1"]
            matched = next((u for u in self.store.users if u.id == uid), None)
            return _FakeResult([matched] if matched is not None else [])

        # 3. Contact lookup / lock
        if "\nFROM contacts" in sql_head and "WHERE contacts.id =" in sql:
            if "FOR UPDATE" in sql:
                assert statement._execution_options.get("populate_existing") is True
            cid = params["id_1"]
            scoped_uid = params.get("created_by_id_1")
            matched = next((c for c in self.store.contacts if c.id == cid), None)
            if matched is not None and scoped_uid is not None:
                if not self._own_contact_match(matched, scoped_uid):
                    matched = None
            return _FakeResult([matched] if matched is not None else [])

        # 4. Company lookup / lock
        if "\nFROM companies" in sql_head and "WHERE companies.id =" in sql:
            if "FOR UPDATE" in sql:
                assert statement._execution_options.get("populate_existing") is True
            comp_id = params["id_1"]
            scoped_uid = params.get("created_by_id_1")
            matched = next((c for c in self.store.companies if c.id == comp_id), None)
            if matched is not None and scoped_uid is not None:
                if not self._own_company_match(matched, scoped_uid):
                    matched = None
            return _FakeResult([matched] if matched is not None else [])

        # 5. Lead queries
        if "\nFROM leads" in sql_head:
            # 5a. Single lead lookup (or existence check for activities)
            if "WHERE leads.id =" in sql:
                if "FOR UPDATE" in sql:
                    assert statement._execution_options.get("populate_existing") is True
                lid = params["id_1"]
                scoped_uid = params.get("created_by_id_1")
                matched = next((l for l in self.store.leads if l.id == lid), None)
                if matched is not None and scoped_uid is not None:
                    if not self._own_lead_match(matched, scoped_uid):
                        matched = None
                if "SELECT leads.id \nFROM leads" in sql_head:
                    return _FakeResult([matched.id] if matched is not None else [])
                if matched is not None:
                    self._snapshot_lead(matched)
                return _FakeResult([matched] if matched is not None else [])

            # 5b. Filtered lead count or list
            filtered = list(self.store.leads)
            if "leads.created_by_id =" in sql:
                scoped_uid = params["created_by_id_1"]
                filtered = [l for l in filtered if self._own_lead_match(l, scoped_uid)]
            if "leads.title ILIKE" in sql:
                search_pattern = params["title_1"]
                filtered = [
                    l
                    for l in filtered
                    if self._matches_ilike(l.title, search_pattern)
                    or self._matches_ilike(l.description, search_pattern)
                ]
            if "leads.status =" in sql:
                filtered = [l for l in filtered if l.status == params["status_1"]]
            if "leads.priority =" in sql:
                filtered = [l for l in filtered if l.priority == params["priority_1"]]
            if "leads.source =" in sql:
                filtered = [l for l in filtered if l.source == params["source_1"]]
            if "assigned_to_id_2" in params or (
                "leads.assigned_to_id =" in sql and "leads.created_by_id =" not in sql
            ):
                key = "assigned_to_id_2" if "assigned_to_id_2" in params else "assigned_to_id_1"
                filtered = [l for l in filtered if l.assigned_to_id == params[key]]
            if "leads.company_id =" in sql:
                filtered = [l for l in filtered if l.company_id == params["company_id_1"]]
            if "leads.primary_contact_id =" in sql:
                filtered = [
                    l
                    for l in filtered
                    if l.primary_contact_id == params["primary_contact_id_1"]
                ]
            if "leads.is_archived IS true" in sql:
                filtered = [l for l in filtered if l.is_archived]
            elif "leads.is_archived IS false" in sql:
                filtered = [l for l in filtered if not l.is_archived]

            if "count(" in sql.lower():
                return _FakeResult([len(filtered)])

            ordered = sorted(
                filtered,
                key=lambda l: (l.created_at, -l.id.int),
                reverse=True,
            )
            limit = int(params["param_1"])
            offset = int(params.get("param_2", 0))
            return _FakeResult(ordered[offset : offset + limit])

        # 6. LeadActivity queries
        if "\nFROM lead_activities" in sql_head:
            lid = params["lead_id_1"]
            filtered = [a for a in self.store.activities if a.lead_id == lid]
            if "lead_activities.activity_type =" in sql:
                filtered = [
                    a for a in filtered if a.activity_type == params["activity_type_1"]
                ]

            if "count(" in sql.lower():
                return _FakeResult([len(filtered)])

            if "occurred_at DESC" in sql:
                ordered = sorted(
                    filtered,
                    key=lambda a: (a.occurred_at, a.created_at, -a.id.int),
                    reverse=True,
                )
            else:
                ordered = sorted(
                    filtered,
                    key=lambda a: (a.occurred_at, a.created_at, a.id),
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


class LeadAndActivityAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime.now(timezone.utc)
        self.admin = self._user(UserRole.ADMIN, "admin@aisalesflow.local")
        self.manager = self._user(UserRole.SALES_MANAGER, "manager@aisalesflow.local")
        self.exec_a = self._user(UserRole.SALES_EXECUTIVE, "execa@aisalesflow.local")
        self.exec_b = self._user(UserRole.SALES_EXECUTIVE, "execb@aisalesflow.local")
        self.inactive_user = self._user(
            UserRole.SALES_EXECUTIVE, "inactive@aisalesflow.local", is_active=False
        )

        self.sessions = {
            u.id: self._session(u.id)
            for u in (self.admin, self.manager, self.exec_a, self.exec_b)
        }
        self.store = _FakeLeadStore(
            users=[self.admin, self.manager, self.exec_a, self.exec_b, self.inactive_user],
            sessions=list(self.sessions.values()),
        )

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def _user(
        self, role: UserRole, email: str, *, is_active: bool = True
    ) -> User:
        return User(
            id=uuid.uuid4(),
            full_name=f"User {email}",
            email=email,
            password_hash="unused",
            role=role,
            is_active=is_active,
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
        fail_on_commit: Exception | None = None,
    ) -> tuple[int, dict[str, object], _FakeLeadsPostgreSQLSession]:
        fake_db = _FakeLeadsPostgreSQLSession(
            self.store, fail_on_commit=fail_on_commit
        )
        app.dependency_overrides[get_db] = lambda: fake_db
        headers = (
            {"Authorization": f"Bearer {self._token(user)}"} if user is not None else None
        )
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
        name: str = "Acme",
        created_by_id: uuid.UUID | None = None,
        is_archived: bool = False,
    ) -> Company:
        company = Company(
            id=uuid.uuid4(),
            name=name,
            normalized_name=name.lower(),
            created_by_id=created_by_id or self.manager.id,
            is_archived=is_archived,
            created_at=self.now,
            updated_at=self.now,
        )
        self.store.companies.append(company)
        return company

    def _seed_contact(
        self,
        *,
        full_name: str = "Alice",
        company_id: uuid.UUID | None = None,
        created_by_id: uuid.UUID | None = None,
        is_archived: bool = False,
    ) -> Contact:
        contact = Contact(
            id=uuid.uuid4(),
            company_id=company_id,
            full_name=full_name,
            created_by_id=created_by_id or self.manager.id,
            is_archived=is_archived,
            created_at=self.now,
            updated_at=self.now,
        )
        self.store.contacts.append(contact)
        return contact

    def _seed_lead(
        self,
        *,
        title: str = "Seed Lead",
        company_id: uuid.UUID | None = None,
        primary_contact_id: uuid.UUID | None = None,
        lead_status: LeadStatus = LeadStatus.NEW,
        priority: LeadPriority = LeadPriority.MEDIUM,
        source: LeadSource = LeadSource.OTHER,
        currency: str = "USD",
        assigned_to_id: uuid.UUID | None = None,
        created_by_id: uuid.UUID | None = None,
        is_archived: bool = False,
        offset_seconds: int = 0,
    ) -> Lead:
        lead = Lead(
            id=uuid.uuid4(),
            title=title,
            company_id=company_id,
            primary_contact_id=primary_contact_id,
            status=lead_status,
            priority=priority,
            source=source,
            currency=currency,
            assigned_to_id=assigned_to_id,
            created_by_id=created_by_id or self.manager.id,
            is_archived=is_archived,
            created_at=self.now + timedelta(seconds=offset_seconds),
            updated_at=self.now + timedelta(seconds=offset_seconds),
        )
        self.store.leads.append(lead)
        return lead

    def test_auth_permissions_and_own_vs_all_visibility(self) -> None:
        lead_a = self._seed_lead(title="ExecA Own", created_by_id=self.exec_a.id)
        lead_assigned_to_a = self._seed_lead(
            title="Assigned To ExecA",
            created_by_id=self.manager.id,
            assigned_to_id=self.exec_a.id,
        )
        lead_b = self._seed_lead(
            title="ExecB Lead",
            created_by_id=self.exec_b.id,
            assigned_to_id=self.exec_b.id,
        )
        comp_b = self._seed_company(name="CompB", created_by_id=self.exec_b.id)
        contact_b = self._seed_contact(
            full_name="ContactB", company_id=comp_b.id, created_by_id=self.exec_b.id
        )

        # Unauthenticated -> 401 across all endpoints
        for method, path, payload in (
            ("POST", "/api/v1/leads", {"title": "Unauth"}),
            ("GET", "/api/v1/leads", None),
            ("GET", f"/api/v1/leads/{lead_a.id}", None),
            ("PATCH", f"/api/v1/leads/{lead_a.id}", {"title": "X"}),
            ("PATCH", f"/api/v1/leads/{lead_a.id}/archive", None),
            ("PATCH", f"/api/v1/leads/{lead_a.id}/assign", {"assigned_to_id": None}),
            ("PATCH", f"/api/v1/leads/{lead_a.id}/status", {"status": "qualified"}),
            ("GET", f"/api/v1/leads/{lead_a.id}/activities", None),
            (
                "POST",
                f"/api/v1/leads/{lead_a.id}/activities",
                {"activity_type": "note", "summary": "Hello"},
            ),
        ):
            st, _, _ = self._call(method, path, user=None, payload=payload)
            self.assertEqual(st, status.HTTP_401_UNAUTHORIZED)

        # Sales Executive lacks assign & archive -> 403
        st_assign_403, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_a.id}/assign",
            user=self.exec_a,
            payload={"assigned_to_id": str(self.exec_a.id)},
        )
        self.assertEqual(st_assign_403, status.HTTP_403_FORBIDDEN)

        st_arch_403, _, _ = self._call(
            "PATCH", f"/api/v1/leads/{lead_a.id}/archive", user=self.exec_a
        )
        self.assertEqual(st_arch_403, status.HTTP_403_FORBIDDEN)

        # Sales Executive cannot assign lead to another user via POST /leads without LEADS_ASSIGN -> 403
        st_create_assign_403, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.exec_a,
            payload={"title": "Escalation", "assigned_to_id": str(self.exec_b.id)},
        )
        self.assertEqual(st_create_assign_403, status.HTTP_403_FORBIDDEN)

        # Self-assignment on creation without LEADS_ASSIGN is allowed
        st_self_assign, created_self, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.exec_a,
            payload={"title": "Self Owned", "assigned_to_id": str(self.exec_a.id)},
        )
        self.assertEqual(st_self_assign, status.HTTP_201_CREATED)
        self.assertEqual(created_self["assigned_to_id"], str(self.exec_a.id))

        # Exec A cannot attach inaccessible Company B or Contact B -> 404
        st_bad_comp, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.exec_a,
            payload={"title": "Bad Comp", "company_id": str(comp_b.id)},
        )
        self.assertEqual(st_bad_comp, status.HTTP_404_NOT_FOUND)

        st_bad_contact, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.exec_a,
            payload={"title": "Bad Contact", "primary_contact_id": str(contact_b.id)},
        )
        self.assertEqual(st_bad_contact, status.HTTP_404_NOT_FOUND)

        # Exec A OWN list shows own/assigned leads only, hides Exec B's lead
        st_list_a, body_a, _ = self._call("GET", "/api/v1/leads", user=self.exec_a)
        self.assertEqual(st_list_a, status.HTTP_200_OK)
        visible_ids = {item["id"] for item in body_a["items"]}
        self.assertIn(str(lead_a.id), visible_ids)
        self.assertIn(str(lead_assigned_to_a.id), visible_ids)
        self.assertNotIn(str(lead_b.id), visible_ids)

        # Exec A cannot read/update/transition/list-activities/create-activity on lead_b -> 404
        for method, path, payload in (
            ("GET", f"/api/v1/leads/{lead_b.id}", None),
            ("PATCH", f"/api/v1/leads/{lead_b.id}", {"title": "Hijack"}),
            ("PATCH", f"/api/v1/leads/{lead_b.id}/status", {"status": "qualified"}),
            ("GET", f"/api/v1/leads/{lead_b.id}/activities", None),
            (
                "POST",
                f"/api/v1/leads/{lead_b.id}/activities",
                {"activity_type": "note", "summary": "IDOR"},
            ),
        ):
            st_idor, _, _ = self._call(method, path, user=self.exec_a, payload=payload)
            self.assertEqual(st_idor, status.HTTP_404_NOT_FOUND)

        # Custom Option B context: LEADS_CREATE without LEADS_TRANSITION_STATUS blocks non-NEW status
        custom_ctx = AccessContext(
            user=self.exec_a,
            permissions={Permission.LEADS_CREATE: AccessScope.OWN},
        )
        app.dependency_overrides[get_access_context] = lambda: custom_ctx
        st_status_403, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.exec_a,
            payload={"title": "Skip Status", "status": "qualified"},
        )
        self.assertEqual(st_status_403, status.HTTP_403_FORBIDDEN)

    def test_company_and_contact_consistency_and_archive_validation(self) -> None:
        comp_a = self._seed_company(name="Comp A")
        comp_b = self._seed_company(name="Comp B")
        comp_arch = self._seed_company(name="Comp Arch", is_archived=True)

        contact_a = self._seed_contact(full_name="Alice A", company_id=comp_a.id)
        contact_b = self._seed_contact(full_name="Bob B", company_id=comp_b.id)
        contact_solo = self._seed_contact(full_name="Solo S", company_id=None)
        contact_arch = self._seed_contact(
            full_name="Old C", company_id=comp_a.id, is_archived=True
        )

        # Valid 4 combinations
        for payload in (
            {"title": "No Links"},
            {"title": "Comp Only", "company_id": str(comp_a.id)},
            {
                "title": "Comp + Contact",
                "company_id": str(comp_a.id),
                "primary_contact_id": str(contact_a.id),
            },
            {"title": "Standalone Contact", "primary_contact_id": str(contact_solo.id)},
        ):
            st, _, _ = self._call("POST", "/api/v1/leads", user=self.manager, payload=payload)
            self.assertEqual(st, status.HTTP_201_CREATED)

        # Mismatched Company and Contact -> 409
        st_mis, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={
                "title": "Mismatch",
                "company_id": str(comp_a.id),
                "primary_contact_id": str(contact_b.id),
            },
        )
        self.assertEqual(st_mis, status.HTTP_409_CONFLICT)

        # Contact belongs to Comp A while Lead has company_id=None -> 409
        st_missing_comp, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={
                "title": "Missing Comp",
                "primary_contact_id": str(contact_a.id),
            },
        )
        self.assertEqual(st_missing_comp, status.HTTP_409_CONFLICT)

        # Archived Company / Contact -> 409
        st_arch_co, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={"title": "Arch Co", "company_id": str(comp_arch.id)},
        )
        self.assertEqual(st_arch_co, status.HTTP_409_CONFLICT)

        st_arch_ct, _, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={
                "title": "Arch Ct",
                "company_id": str(comp_a.id),
                "primary_contact_id": str(contact_arch.id),
            },
        )
        self.assertEqual(st_arch_ct, status.HTTP_409_CONFLICT)

        # PATCH consistency check: changing company_id while contact_a remains attached -> 409
        st_l, lead_a, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={
                "title": "Patch Check",
                "company_id": str(comp_a.id),
                "primary_contact_id": str(contact_a.id),
            },
        )
        self.assertEqual(st_l, status.HTTP_201_CREATED)
        lead_id = lead_a["id"]

        st_patch_mis, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}",
            user=self.manager,
            payload={"company_id": str(comp_b.id)},
        )
        self.assertEqual(st_patch_mis, status.HTTP_409_CONFLICT)

        # Clearing company_id without clearing contact_a -> 409
        st_patch_clr, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}",
            user=self.manager,
            payload={"company_id": None},
        )
        self.assertEqual(st_patch_clr, status.HTTP_409_CONFLICT)

        # Updating both together to (comp_b, contact_b) -> 200
        st_patch_ok, updated_both, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}",
            user=self.manager,
            payload={"company_id": str(comp_b.id), "primary_contact_id": str(contact_b.id)},
        )
        self.assertEqual(st_patch_ok, status.HTTP_200_OK)
        self.assertEqual(updated_both["company_id"], str(comp_b.id))
        self.assertEqual(updated_both["primary_contact_id"], str(contact_b.id))

        # Updating metadata on a lead whose existing Company/Contact was later archived still works
        comp_b.is_archived = True
        contact_b.is_archived = True
        st_meta_ok, meta_updated, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}",
            user=self.manager,
            payload={"priority": "urgent"},
        )
        self.assertEqual(st_meta_ok, status.HTTP_200_OK)
        self.assertEqual(meta_updated["priority"], "urgent")

    def test_status_transition_matrix_close_reason_and_reopen(self) -> None:
        st_cr, created, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={"title": "Pipeline Lead"},
        )
        self.assertEqual(st_cr, status.HTTP_201_CREATED)
        lead_id = created["id"]

        # Ordinary PATCH cannot bypass status transitions -> 422
        st_bypass, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}",
            user=self.manager,
            payload={"status": "won"},
        )
        self.assertEqual(st_bypass, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Invalid status value -> 422
        st_invalid_enum, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}/status",
            user=self.manager,
            payload={"status": "not_a_real_status"},
        )
        self.assertEqual(st_invalid_enum, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Disallowed transition new -> won -> 409
        st_jump, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}/status",
            user=self.manager,
            payload={"status": "won"},
        )
        self.assertEqual(st_jump, status.HTTP_409_CONFLICT)

        # lost/disqualified require nonblank close_reason -> 422
        for closing_status in ("lost", "disqualified"):
            st_no_reason, _, _ = self._call(
                "PATCH",
                f"/api/v1/leads/{lead_id}/status",
                user=self.manager,
                payload={"status": closing_status, "close_reason": "   "},
            )
            self.assertEqual(st_no_reason, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Transition new -> lost sets closed_at and close_reason
        st_lost, lost_body, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}/status",
            user=self.manager,
            payload={"status": "lost", "close_reason": "Budget frozen for Q1"},
        )
        self.assertEqual(st_lost, status.HTTP_200_OK)
        self.assertEqual(lost_body["status"], "lost")
        self.assertEqual(lost_body["close_reason"], "Budget frozen for Q1")
        self.assertIsNotNone(lost_body["closed_at"])

        # Reopen lost -> qualified clears close_reason & closed_at
        st_reopen, reopened, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}/status",
            user=self.manager,
            payload={"status": "qualified"},
        )
        self.assertEqual(st_reopen, status.HTTP_200_OK)
        self.assertEqual(reopened["status"], "qualified")
        self.assertIsNone(reopened["close_reason"])
        self.assertIsNone(reopened["closed_at"])

        # Progress through pipeline -> proposal_sent -> won
        for next_status in ("contacted", "replied", "interested", "proposal_sent", "won"):
            st_step, body_step, _ = self._call(
                "PATCH",
                f"/api/v1/leads/{lead_id}/status",
                user=self.manager,
                payload={"status": next_status},
            )
            self.assertEqual(st_step, status.HTTP_200_OK)
            self.assertEqual(body_step["status"], next_status)
            if next_status == "won":
                self.assertIsNotNone(body_step["closed_at"])

        # Terminal won blocks any transition out (including lost or won) -> 409
        for blocked in ("qualified", "lost", "disqualified", "won"):
            payload = {"status": blocked}
            if blocked in ("lost", "disqualified"):
                payload["close_reason"] = "Test"
            st_term, _, _ = self._call(
                "PATCH",
                f"/api/v1/leads/{lead_id}/status",
                user=self.manager,
                payload=payload,
            )
            self.assertEqual(st_term, status.HTTP_409_CONFLICT)

    def test_lead_assignment_eligibility_and_unassign(self) -> None:
        lead = self._seed_lead(title="Assignable Deal", created_by_id=self.manager.id)

        # Assign to active executive -> 200 & logs assignment_changed
        st_ok, body_ok, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead.id}/assign",
            user=self.manager,
            payload={"assigned_to_id": str(self.exec_a.id)},
        )
        self.assertEqual(st_ok, status.HTTP_200_OK)
        self.assertEqual(body_ok["assigned_to_id"], str(self.exec_a.id))
        self.assertEqual(
            sum(
                1
                for a in self.store.activities
                if a.lead_id == lead.id and a.activity_type == LeadActivityType.ASSIGNMENT_CHANGED
            ),
            1,
        )

        # Re-assigning the same owner is a clean no-op without duplicate activity
        st_noop, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead.id}/assign",
            user=self.manager,
            payload={"assigned_to_id": str(self.exec_a.id)},
        )
        self.assertEqual(st_noop, status.HTTP_200_OK)
        self.assertEqual(
            sum(
                1
                for a in self.store.activities
                if a.lead_id == lead.id and a.activity_type == LeadActivityType.ASSIGNMENT_CHANGED
            ),
            1,
        )

        # Nonexistent user -> 404
        st_404, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead.id}/assign",
            user=self.manager,
            payload={"assigned_to_id": str(uuid.uuid4())},
        )
        self.assertEqual(st_404, status.HTTP_404_NOT_FOUND)

        # Inactive user -> 409
        st_inactive, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead.id}/assign",
            user=self.manager,
            payload={"assigned_to_id": str(self.inactive_user.id)},
        )
        self.assertEqual(st_inactive, status.HTTP_409_CONFLICT)

        # Target user whose permission profile lacks LEADS_READ / LEADS_UPDATE -> 409
        restricted_ctx = AccessContext(
            user=self.exec_b,
            permissions={Permission.COMPANIES_READ: AccessScope.OWN},
        )
        with patch(
            "app.modules.leads.service.resolve_access_context",
            return_value=restricted_ctx,
        ):
            st_inelig, _, _ = self._call(
                "PATCH",
                f"/api/v1/leads/{lead.id}/assign",
                user=self.manager,
                payload={"assigned_to_id": str(self.exec_b.id)},
            )
        self.assertEqual(st_inelig, status.HTTP_409_CONFLICT)

        # Unassign -> 200 & logs assignment_changed
        st_unassign, body_un, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead.id}/assign",
            user=self.manager,
            payload={"assigned_to_id": None},
        )
        self.assertEqual(st_unassign, status.HTTP_200_OK)
        self.assertIsNone(body_un["assigned_to_id"])
        self.assertEqual(
            sum(
                1
                for a in self.store.activities
                if a.lead_id == lead.id and a.activity_type == LeadActivityType.ASSIGNMENT_CHANGED
            ),
            2,
        )

    def test_lead_crud_search_filters_and_archive(self) -> None:
        comp = self._seed_company(name="SearchCo")
        # Protected fields and invalid values -> 422
        for bad_field in (
            "id",
            "created_by_id",
            "last_activity_at",
            "closed_at",
            "is_archived",
            "created_at",
        ):
            st_bad, _, _ = self._call(
                "POST",
                "/api/v1/leads",
                user=self.manager,
                payload={"title": "Test", bad_field: "tamper"},
            )
            self.assertEqual(st_bad, status.HTTP_422_UNPROCESSABLE_CONTENT)

        for invalid_payload in (
            {"title": "   "},
            {"title": "Ok", "currency": "us"},
            {"title": "Ok", "currency": "123"},
            {"title": "Ok", "estimated_budget": -1},
            {"title": "Ok", "next_follow_up_at": "2026-12-20T10:00:00"},
        ):
            st_inv, _, _ = self._call(
                "POST", "/api/v1/leads", user=self.manager, payload=invalid_payload
            )
            self.assertEqual(st_inv, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Create lead with budget, lowercase currency, and timezone-aware follow-up
        st_cr, created, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={
                "title": "  100%_Custom AI Platform  ",
                "company_id": str(comp.id),
                "priority": "high",
                "source": "referral",
                "estimated_budget": "25000.50",
                "currency": " eur ",
                "next_follow_up_at": "2026-12-25T15:30:00+05:30",
            },
        )
        self.assertEqual(st_cr, status.HTTP_201_CREATED)
        self.assertEqual(created["title"], "100%_Custom AI Platform")
        self.assertEqual(created["currency"], "EUR")
        self.assertEqual(Decimal(str(created["estimated_budget"])), Decimal("25000.50"))
        self.assertIsNotNone(created["last_activity_at"])
        lead_id = uuid.UUID(str(created["id"]))

        # Updating with identical title emits no duplicate lead_updated activity
        st_same, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}",
            user=self.manager,
            payload={"title": "100%_Custom AI Platform"},
        )
        self.assertEqual(st_same, status.HTTP_200_OK)
        self.assertEqual(
            sum(
                1
                for a in self.store.activities
                if a.lead_id == lead_id and a.activity_type == LeadActivityType.LEAD_UPDATED
            ),
            0,
        )

        # Updating description creates ONE lead_updated activity with changed_fields metadata
        st_changed, _, _ = self._call(
            "PATCH",
            f"/api/v1/leads/{lead_id}",
            user=self.manager,
            payload={"description": "Enterprise RAG pipeline"},
        )
        self.assertEqual(st_changed, status.HTTP_200_OK)
        updated_acts = [
            a
            for a in self.store.activities
            if a.lead_id == lead_id and a.activity_type == LeadActivityType.LEAD_UPDATED
        ]
        self.assertEqual(len(updated_acts), 1)
        self.assertEqual(updated_acts[0].metadata_json, {"changed_fields": ["description"]})

        # Seed second lead for search & pagination
        self._seed_lead(
            title="Plain Portal",
            priority=LeadPriority.LOW,
            source=LeadSource.LINKEDIN,
            offset_seconds=10,
        )

        st_search, body_search, _ = self._call(
            "GET",
            "/api/v1/leads",
            user=self.manager,
            query="search=100%25_&priority=high&source=referral",
        )
        self.assertEqual(st_search, status.HTTP_200_OK)
        self.assertEqual(body_search["total"], 1)
        self.assertEqual(body_search["items"][0]["id"], str(lead_id))

        st_p2, body_p2, _ = self._call(
            "GET",
            "/api/v1/leads",
            user=self.manager,
            query="page=2&page_size=1",
        )
        self.assertEqual(st_p2, status.HTTP_200_OK)
        self.assertEqual(body_p2["total"], 2)
        self.assertEqual(body_p2["total_pages"], 2)
        self.assertEqual(body_p2["items"][0]["id"], str(lead_id))

        # Archive lead -> idempotent & preserves history while blocking subsequent mutations
        st_arch, arch_body, _ = self._call(
            "PATCH", f"/api/v1/leads/{lead_id}/archive", user=self.manager
        )
        self.assertEqual(st_arch, status.HTTP_200_OK)
        self.assertTrue(arch_body["is_archived"])

        st_arch2, _, _ = self._call(
            "PATCH", f"/api/v1/leads/{lead_id}/archive", user=self.admin
        )
        self.assertEqual(st_arch2, status.HTTP_200_OK)
        self.assertEqual(
            sum(
                1
                for a in self.store.activities
                if a.lead_id == lead_id and a.activity_type == LeadActivityType.LEAD_ARCHIVED
            ),
            1,
        )

        for method, path, payload in (
            ("PATCH", f"/api/v1/leads/{lead_id}", {"title": "New"}),
            ("PATCH", f"/api/v1/leads/{lead_id}/assign", {"assigned_to_id": None}),
            ("PATCH", f"/api/v1/leads/{lead_id}/status", {"status": "qualified"}),
            (
                "POST",
                f"/api/v1/leads/{lead_id}/activities",
                {"activity_type": "note", "summary": "Late"},
            ),
        ):
            st_blk, _, _ = self._call(method, path, user=self.manager, payload=payload)
            self.assertEqual(st_blk, status.HTTP_409_CONFLICT)

        # Archived lead and its activities remain readable
        st_list_arch, body_list_arch, _ = self._call(
            "GET", "/api/v1/leads", user=self.manager, query="is_archived=true"
        )
        self.assertEqual(st_list_arch, status.HTTP_200_OK)
        self.assertEqual(body_list_arch["total"], 1)
        self.assertEqual(body_list_arch["items"][0]["id"], str(lead_id))

        st_get_arch, _, _ = self._call(
            "GET", f"/api/v1/leads/{lead_id}", user=self.manager
        )
        self.assertEqual(st_get_arch, status.HTTP_200_OK)
        st_acts_arch, acts_arch, _ = self._call(
            "GET", f"/api/v1/leads/{lead_id}/activities", user=self.manager
        )
        self.assertEqual(st_acts_arch, status.HTTP_200_OK)
        self.assertGreaterEqual(acts_arch["total"], 2)

    def test_lead_activities_append_only_chronology_and_last_activity_sync(self) -> None:
        st_cr, created, _ = self._call(
            "POST",
            "/api/v1/leads",
            user=self.manager,
            payload={"title": "Timeline Lead"},
        )
        self.assertEqual(st_cr, status.HTTP_201_CREATED)
        lead_id = uuid.UUID(str(created["id"]))
        initial_last = datetime.fromisoformat(str(created["last_activity_at"]))

        # System activity types cannot be spoofed by clients -> 422
        for spoof_type in (
            "lead_created",
            "lead_updated",
            "status_changed",
            "assignment_changed",
            "lead_archived",
        ):
            st_spoof, _, _ = self._call(
                "POST",
                f"/api/v1/leads/{lead_id}/activities",
                user=self.manager,
                payload={"activity_type": spoof_type, "summary": "Spoof"},
            )
            self.assertEqual(st_spoof, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Protected fields in body -> 422
        for bad_field in ("id", "lead_id", "actor_id", "created_at"):
            st_prot, _, _ = self._call(
                "POST",
                f"/api/v1/leads/{lead_id}/activities",
                user=self.manager,
                payload={
                    "activity_type": "note",
                    "summary": "Valid",
                    bad_field: str(uuid.uuid4()),
                },
            )
            self.assertEqual(st_prot, status.HTTP_422_UNPROCESSABLE_CONTENT)

        # Post newer activity -> moves last_activity_at forward
        newer_ts = initial_last + timedelta(hours=2)
        st_new, act_new, _ = self._call(
            "POST",
            f"/api/v1/leads/{lead_id}/activities",
            user=self.manager,
            payload={
                "activity_type": "call",
                "summary": "Discovery call completed",
                "details": "Discussed MVP scope",
                "metadata_json": {"duration_minutes": 30},
                "occurred_at": newer_ts.isoformat(),
            },
        )
        self.assertEqual(st_new, status.HTTP_201_CREATED)
        self.assertEqual(act_new["actor_id"], str(self.manager.id))
        self.assertEqual(act_new["metadata_json"], {"duration_minutes": 30})

        _, lead_after_new, _ = self._call(
            "GET", f"/api/v1/leads/{lead_id}", user=self.manager
        )
        self.assertEqual(
            datetime.fromisoformat(str(lead_after_new["last_activity_at"])),
            newer_ts,
        )

        # Insert older backdated activity -> must NOT move last_activity_at backwards
        older_ts = initial_last - timedelta(days=1)
        st_old, _, _ = self._call(
            "POST",
            f"/api/v1/leads/{lead_id}/activities",
            user=self.manager,
            payload={
                "activity_type": "email_logged",
                "summary": "Backdated inbound email",
                "occurred_at": older_ts.isoformat(),
            },
        )
        self.assertEqual(st_old, status.HTTP_201_CREATED)

        _, lead_after_old, _ = self._call(
            "GET", f"/api/v1/leads/{lead_id}", user=self.manager
        )
        self.assertEqual(
            datetime.fromisoformat(str(lead_after_old["last_activity_at"])),
            newer_ts,
        )

        # Chronological ordering ASC vs DESC + pagination + filter
        st_asc, asc_body, _ = self._call(
            "GET",
            f"/api/v1/leads/{lead_id}/activities",
            user=self.manager,
            query="sort_order=asc&page=1&page_size=2",
        )
        self.assertEqual(st_asc, status.HTTP_200_OK)
        self.assertEqual(asc_body["total"], 3)
        self.assertEqual(asc_body["total_pages"], 2)
        self.assertEqual(asc_body["items"][0]["summary"], "Backdated inbound email")

        st_desc, desc_body, _ = self._call(
            "GET",
            f"/api/v1/leads/{lead_id}/activities",
            user=self.manager,
            query="sort_order=desc",
        )
        self.assertEqual(st_desc, status.HTTP_200_OK)
        self.assertEqual(desc_body["items"][0]["summary"], "Discovery call completed")

        st_filt, filt_body, _ = self._call(
            "GET",
            f"/api/v1/leads/{lead_id}/activities",
            user=self.manager,
            query="activity_type=call",
        )
        self.assertEqual(st_filt, status.HTTP_200_OK)
        self.assertEqual(filt_body["total"], 1)

        # No update/delete endpoint for activities -> 405
        st_del, _, _ = self._call(
            "DELETE", f"/api/v1/leads/{lead_id}/activities", user=self.manager
        )
        self.assertEqual(st_del, status.HTTP_405_METHOD_NOT_ALLOWED)

        # DB failure triggers rollback and leaves lead.last_activity_at unchanged
        err_db = _FakeLeadsPostgreSQLSession(
            self.store, fail_on_commit=SQLAlchemyError("DB write failed")
        )
        ctx = AccessContext(
            user=self.manager,
            permissions={Permission.LEAD_ACTIVITIES_CREATE: AccessScope.ALL},
        )
        with self.assertRaises(SQLAlchemyError):
            create_lead_activity(
                err_db,
                lead_id,
                LeadActivityCreateRequest(
                    activity_type=LeadActivityType.NOTE,
                    summary="Rolled back",
                    occurred_at=newer_ts + timedelta(hours=5),
                ),
                ctx,
            )
        self.assertTrue(err_db.rolled_back)
        stored_lead = next(l for l in self.store.leads if l.id == lead_id)
        self.assertEqual(stored_lead.last_activity_at, newer_ts)

    def test_openapi_lead_routes_registered(self) -> None:
        spec = app.openapi()
        paths = spec["paths"]
        self.assertEqual(set(paths["/api/v1/leads"].keys()), {"post", "get"})
        self.assertEqual(set(paths["/api/v1/leads/{lead_id}"].keys()), {"get", "patch"})
        self.assertEqual(set(paths["/api/v1/leads/{lead_id}/archive"].keys()), {"patch"})
        self.assertEqual(set(paths["/api/v1/leads/{lead_id}/assign"].keys()), {"patch"})
        self.assertEqual(set(paths["/api/v1/leads/{lead_id}/status"].keys()), {"patch"})
        self.assertEqual(
            set(paths["/api/v1/leads/{lead_id}/activities"].keys()),
            {"get", "post"},
        )


if __name__ == "__main__":
    unittest.main()
