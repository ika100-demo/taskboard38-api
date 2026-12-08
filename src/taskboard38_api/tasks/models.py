"""Task request and response models."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    StrictStr,
    StringConstraints,
    field_serializer,
)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_due_date(value: Any) -> date | None:
    """Accept only a YYYY-MM-DD string naming a real calendar date, or None."""
    if value is None:
        return None
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        raise ValueError("due_date must be a calendar date in YYYY-MM-DD format")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("due_date must be a valid calendar date in YYYY-MM-DD format") from exc


class TaskCreate(BaseModel):
    """Body of a create-task request; unknown fields are ignored."""

    title: Annotated[
        StrictStr,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]
    due_date: Annotated[date | None, BeforeValidator(_parse_due_date)] = None


class Task(BaseModel):
    """A stored task."""

    id: UUID
    title: str
    due_date: date | None
    created_at: datetime

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
