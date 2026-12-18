from fastapi import FastAPI, HTTPException, status

import app.db.model_registry  # noqa: F401
from app.core.config import settings
from app.db.database import check_database_connection
from app.modules.auth.router import router as auth_router
from app.modules.companies.router import router as companies_router
from app.modules.contacts.router import router as contacts_router
from app.modules.leads.router import router as leads_router
from app.modules.users.router import router as users_router

app = FastAPI(title=settings.APP_NAME)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(companies_router, prefix="/api/v1")
app.include_router(contacts_router, prefix="/api/v1")
app.include_router(leads_router, prefix="/api/v1")


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return basic application health status without touching the database."""
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
    }


@app.get("/health/db")
def database_health_check() -> dict[str, str]:
    """Verify PostgreSQL connectivity using the configured SQLAlchemy engine."""
    try:
        check_database_connection()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from None
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed.",
        ) from None

    return {
        "status": "connected",
        "database": "healthy",
    }
