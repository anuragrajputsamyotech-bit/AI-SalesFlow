import uuid

from sqlalchemy import ColumnElement, and_, exists, or_, select, true

from app.core.permissions import AccessContext, AccessScope, Permission
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.leads.models import Lead


def company_access_filter(
    access_context: AccessContext,
    permission: Permission,
) -> ColumnElement[bool]:
    """Build SQL WHERE predicate enforcing Company visibility for the granted scope.

    Ownership policy:
    - ALL scope: unrestricted access to all company rows.
    - OWN scope: companies created by the user OR linked to an active Lead assigned
      to the user.
    """
    scope = access_context.get_scope(permission)
    if scope == AccessScope.ALL:
        return true()

    return _own_company_predicate(access_context.user.id)


def can_link_company_for_permission(
    access_context: AccessContext,
    permission: Permission,
) -> ColumnElement[bool]:
    """Return SQL predicate restricting which companies a user may link for permission."""
    if access_context.get_scope(permission) == AccessScope.ALL:
        return true()
    return _own_company_predicate(access_context.user.id)


def can_link_company_for_contact(
    access_context: AccessContext,
    contact_permission: Permission,
) -> ColumnElement[bool]:
    """Return SQL predicate restricting which companies a user may attach to a contact."""
    return can_link_company_for_permission(access_context, contact_permission)


def can_link_contact_for_permission(
    access_context: AccessContext,
    permission: Permission,
) -> ColumnElement[bool]:
    """Return SQL predicate restricting which contacts a user may link for permission."""
    if access_context.get_scope(permission) == AccessScope.ALL:
        return true()
    return _own_contact_predicate(access_context.user.id)


def _own_company_predicate(user_id: uuid.UUID) -> ColumnElement[bool]:
    return or_(
        Company.created_by_id == user_id,
        exists(
            select(Lead.id).where(
                Lead.company_id == Company.id,
                Lead.assigned_to_id == user_id,
                Lead.is_archived.is_(False),
            )
        ),
    )


def _own_contact_predicate(user_id: uuid.UUID) -> ColumnElement[bool]:
    standalone_access = and_(
        Contact.company_id.is_(None),
        or_(
            Contact.created_by_id == user_id,
            exists(
                select(Lead.id).where(
                    Lead.primary_contact_id == Contact.id,
                    Lead.assigned_to_id == user_id,
                    Lead.is_archived.is_(False),
                )
            ),
        ),
    )
    company_linked_access = and_(
        Contact.company_id.is_not(None),
        exists(
            select(Company.id).where(
                Company.id == Contact.company_id,
                _own_company_predicate(user_id),
            )
        ),
        or_(
            Contact.created_by_id == user_id,
            exists(
                select(Lead.id).where(
                    Lead.primary_contact_id == Contact.id,
                    Lead.assigned_to_id == user_id,
                    Lead.is_archived.is_(False),
                )
            ),
            exists(
                select(Lead.id).where(
                    Lead.company_id == Contact.company_id,
                    Lead.assigned_to_id == user_id,
                    Lead.is_archived.is_(False),
                )
            ),
        ),
    )
    return or_(standalone_access, company_linked_access)


def contact_access_filter(
    access_context: AccessContext,
    permission: Permission,
) -> ColumnElement[bool]:
    """Build SQL WHERE predicate enforcing Contact visibility without company bypass.

    Ownership policy:
    - ALL scope: unrestricted access to all contact rows.
    - OWN scope:
      - Standalone contacts (company_id IS NULL): created by the user OR referenced
        as primary_contact_id on an active Lead assigned to the user.
      - Company-linked contacts (company_id IS NOT NULL): the user must have OWN
        visibility to the linked company (created the company or assigned an active
        Lead on that company) AND either created the contact or be assigned an active
        Lead referencing the contact or that company.
    """
    scope = access_context.get_scope(permission)
    if scope == AccessScope.ALL:
        return true()

    return _own_contact_predicate(access_context.user.id)


def lead_access_filter(
    access_context: AccessContext,
    permission: Permission,
) -> ColumnElement[bool]:
    """Build SQL WHERE predicate enforcing Lead visibility for the granted scope.

    Ownership policy:
    - ALL scope: unrestricted access to all lead rows.
    - OWN scope: leads created by the user OR currently assigned to the user.
    """
    scope = access_context.get_scope(permission)
    if scope == AccessScope.ALL:
        return true()

    user_id = access_context.user.id
    return or_(
        Lead.created_by_id == user_id,
        Lead.assigned_to_id == user_id,
    )
