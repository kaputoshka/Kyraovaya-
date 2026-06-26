"""Shared CRUD helpers to reduce duplication in app.py."""

from __future__ import annotations

from datetime import datetime, date
from typing import Optional, List, Type, TypeVar

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

T = TypeVar("T")


def apply_date_range(stmt, column, date_from: Optional[str], date_to: Optional[str]):
    """Apply optional date range filters (YYYY-MM-DD strings) to a SQLAlchemy select."""
    d1 = _parse_date(date_from)
    d2 = _parse_date(date_to)
    if d1:
        stmt = stmt.where(column >= datetime.combine(d1, datetime.min.time()))
    if d2:
        stmt = stmt.where(column <= datetime.combine(d2, datetime.max.time()))
    return stmt


def resolve_by_names(
    db: Session,
    model: Type[T],
    name_column,
    names: List[str],
    label: str = "items",
) -> List[T]:
    """Resolve entities by a list of name values, raising 400 if any are missing."""
    results = db.execute(select(model).where(name_column.in_(names))).scalars().all()
    if len(results) != len(set(names)):
        raise HTTPException(status_code=400, detail=f"Some {label} not found")
    return list(results)


def user_to_out(user, get_user_roles_fn) -> dict:
    """Build a UserOut-compatible dict from a User ORM instance."""
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "roles": get_user_roles_fn(user),
    }


def role_to_out(role) -> dict:
    """Build a RoleOut-compatible dict from a Role ORM instance."""
    return {
        "id": role.id,
        "name": role.name,
        "title": role.title,
        "permissions": [p.code for p in role.permissions],
    }


def _parse_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid date: {s}. Use YYYY-MM-DD")
