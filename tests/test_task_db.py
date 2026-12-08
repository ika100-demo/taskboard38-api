"""Unit tests for the database settings (no database needed)."""

from __future__ import annotations

import pytest

from taskboard38_api.tasks import db


def test_conninfo_unset_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db.conninfo() == ""


def test_conninfo_plain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host:5432/d")
    assert db.conninfo() == "postgresql://u:p@host:5432/d"


def test_conninfo_strips_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@host:5432/d")
    assert db.conninfo() == "postgresql://u:p@host:5432/d"


def test_pool_kwargs_carry_timeouts() -> None:
    assert db.POOL_KWARGS["connect_timeout"] == 2
    assert db.POOL_KWARGS["options"] == "-c statement_timeout=3000"
