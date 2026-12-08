"""Unit tests for mapping title validation errors to contract rule ids."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from pydantic import ValidationError

from taskboard38_api.tasks.models import TaskCreate
from taskboard38_api.tasks.validation import add_rule_ids


def _errors(payload: dict[str, Any]) -> list[dict[str, Any]]:
    with pytest.raises(ValidationError) as info:
        TaskCreate.model_validate(payload)
    return [{**e, "loc": ["body", *e["loc"]]} for e in info.value.errors()]


@pytest.mark.parametrize(
    ("payload", "rule"),
    [
        ({}, "title-required"),
        ({"title": 123}, "title-required"),
        ({"title": None}, "title-required"),
        ({"title": ""}, "title-min"),
        ({"title": "   "}, "title-min"),
        ({"title": "x" * 201}, "title-max"),
    ],
)
def test_title_error_gets_rule(payload: dict[str, Any], rule: str) -> None:
    result = add_rule_ids(_errors(payload), "POST", "/tasks")
    assert [e["rule"] for e in result] == [rule]


def test_tuple_loc_is_mapped() -> None:
    error = {"loc": ("body", "title"), "type": "missing", "msg": "m"}
    assert add_rule_ids([error], "POST", "/tasks")[0]["rule"] == "title-required"


def test_due_date_error_gets_no_rule() -> None:
    result = add_rule_ids(_errors({"title": "ok", "due_date": "nope"}), "POST", "/tasks")
    assert result
    assert all("rule" not in e for e in result)


def test_body_level_error_gets_no_rule() -> None:
    error = {"loc": ["body"], "type": "missing", "msg": "m"}
    assert "rule" not in add_rule_ids([error], "POST", "/tasks")[0]


@pytest.mark.parametrize(("method", "path"), [("PUT", "/tasks"), ("POST", "/other")])
def test_other_method_or_path_gets_no_rule(method: str, path: str) -> None:
    result = add_rule_ids(_errors({}), method, path)
    assert all("rule" not in e for e in result)


def test_input_is_not_mutated() -> None:
    errors = _errors({})
    before = copy.deepcopy(errors)
    add_rule_ids(errors, "POST", "/tasks")
    assert errors == before
