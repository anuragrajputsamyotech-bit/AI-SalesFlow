import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import CompanySize
from app.core.permissions import AccessContext, Permission
from app.core.validators import escape_like_pattern, normalize_company_name
from app.db.errors import is_unique_constraint_violation
from app.modules.companies.models import Company
from app.modules.companies.schemas import CompanyCreateRequest, CompanyUpdateRequest
from app.modules.crm_access import company_access_filter

ACTIVE_COMPANY_DOMAIN_INDEX = "uq_companies_active_domain"


class CompanyNotFoundError(Exception):
    """Raised when a company does not exist or is outside the caller's scope."""


class DuplicateCompanyDomainError(Exception):
    """Raised when an active company already uses the given domain."""


class CompanyArchivedError(Exception):
    """Raised when attempting a standard update on an archived company."""


def _commit_company_with_integrity_handling(db: Session, company: Company) -> Company:
    try:
        db.commit()
        db.refresh(company)
    except IntegrityError as exc:
        db.rollback()
        if is_unique_constraint_violation(exc, ACTIVE_COMPANY_DOMAIN_INDEX):
            raise DuplicateCompanyDomainError(
                "An active company with this domain already exists."
            ) from None
        raise
    except Exception:
        db.rollback()
        raise
    return company


def create_company(
    db: Session,
    company_data: CompanyCreateRequest,
    access_context: AccessContext,
) -> Company:
    """Create a CRM company owned by the authenticated user."""
    if company_data.domain is not None:
        duplicate = db.execute(
            select(Company.id).where(
                Company.domain == company_data.domain,
                Company.is_archived.is_(False),
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            raise DuplicateCompanyDomainError(
                "An active company with this domain already exists."
            )

    company = Company(
        name=company_data.name,
        normalized_name=normalize_company_name(company_data.name),
        website=company_data.website,
        domain=company_data.domain,
        industry=company_data.industry,
        company_size=company_data.company_size,
        country=company_data.country,
        city=company_data.city,
        linkedin_url=company_data.linkedin_url,
        description=company_data.description,
        created_by_id=access_context.user.id,
        is_archived=False,
    )
    db.add(company)
    return _commit_company_with_integrity_handling(db, company)


def list_companies(
    db: Session,
    access_context: AccessContext,
    *,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    company_size: CompanySize | None = None,
    industry: str | None = None,
    country: str | None = None,
    is_archived: bool | None = False,
) -> tuple[list[Company], int]:
    """List companies visible to the caller with pagination, search, and filters."""
    filters = [company_access_filter(access_context, Permission.COMPANIES_READ)]

    if search is not None:
        cleaned_search = search.strip()
        if cleaned_search:
            pattern = f"%{escape_like_pattern(cleaned_search)}%"
            filters.append(
                or_(
                    Company.name.ilike(pattern, escape="\\"),
                    Company.normalized_name.ilike(pattern, escape="\\"),
                    Company.domain.ilike(pattern, escape="\\"),
                    Company.industry.ilike(pattern, escape="\\"),
                    Company.city.ilike(pattern, escape="\\"),
                    Company.country.ilike(pattern, escape="\\"),
                )
            )
    if company_size is not None:
        filters.append(Company.company_size == company_size)
    if industry is not None:
        cleaned_industry = industry.strip()
        if cleaned_industry:
            filters.append(
                Company.industry.ilike(
                    f"%{escape_like_pattern(cleaned_industry)}%",
                    escape="\\",
                )
            )
    if country is not None:
        cleaned_country = country.strip()
        if cleaned_country:
            filters.append(
                Company.country.ilike(
                    f"%{escape_like_pattern(cleaned_country)}%",
                    escape="\\",
                )
            )
    if is_archived is not None:
        filters.append(Company.is_archived.is_(is_archived))

    total = int(
        db.execute(select(func.count()).select_from(Company).where(*filters)).scalar_one()
    )

    offset = (page - 1) * page_size
    items = list(
        db.execute(
            select(Company)
            .where(*filters)
            .order_by(Company.created_at.desc(), Company.id.asc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return items, total


def get_company_by_id(
    db: Session,
    company_id: uuid.UUID,
    access_context: AccessContext,
) -> Company:
    """Retrieve a company visible to the caller or raise CompanyNotFoundError."""
    company = db.execute(
        select(Company).where(
            Company.id == company_id,
            company_access_filter(access_context, Permission.COMPANIES_READ),
        )
    ).scalar_one_or_none()
    if company is None:
        raise CompanyNotFoundError("Company not found.")
    return company


def update_company(
    db: Session,
    company_id: uuid.UUID,
    update_data: CompanyUpdateRequest,
    access_context: AccessContext,
) -> Company:
    """Update mutable company fields inside a row-locked transaction."""
    company = db.execute(
        select(Company)
        .where(
            Company.id == company_id,
            company_access_filter(access_context, Permission.COMPANIES_UPDATE),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if company is None:
        raise CompanyNotFoundError("Company not found.")
    if company.is_archived:
        raise CompanyArchivedError("Archived companies cannot be updated.")

    fields_set = update_data.model_fields_set
    if "domain" in fields_set and update_data.domain is not None and update_data.domain != company.domain:
        duplicate = db.execute(
            select(Company.id).where(
                Company.domain == update_data.domain,
                Company.is_archived.is_(False),
                Company.id != company.id,
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            raise DuplicateCompanyDomainError(
                "An active company with this domain already exists."
            )

    if "name" in fields_set and update_data.name is not None:
        company.name = update_data.name
        company.normalized_name = normalize_company_name(update_data.name)

    for optional_field in (
        "website",
        "domain",
        "industry",
        "company_size",
        "country",
        "city",
        "linkedin_url",
        "description",
    ):
        if optional_field in fields_set:
            setattr(company, optional_field, getattr(update_data, optional_field))

    return _commit_company_with_integrity_handling(db, company)


def archive_company(
    db: Session,
    company_id: uuid.UUID,
    access_context: AccessContext,
) -> Company:
    """Soft-archive a company while preserving all linked contacts and leads."""
    company = db.execute(
        select(Company)
        .where(
            Company.id == company_id,
            company_access_filter(access_context, Permission.COMPANIES_ARCHIVE),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if company is None:
        raise CompanyNotFoundError("Company not found.")
    if company.is_archived:
        return company

    company.is_archived = True
    return _commit_company_with_integrity_handling(db, company)
