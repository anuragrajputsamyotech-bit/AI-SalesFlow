from sqlalchemy.exc import IntegrityError


def is_unique_constraint_violation(exc: IntegrityError, constraint_name: str) -> bool:
    """Return True when IntegrityError is a PostgreSQL 23505 violation for constraint_name."""
    orig = getattr(exc, "orig", None)
    if getattr(orig, "sqlstate", None) != "23505":
        return False

    diag = getattr(orig, "diag", None)
    diag_constraint = getattr(diag, "constraint_name", None)
    if diag_constraint is not None:
        return diag_constraint == constraint_name

    message = str(orig or exc).lower()
    return constraint_name.lower() in message
