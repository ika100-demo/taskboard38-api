"""Map title validation errors of POST /tasks to contract rule ids."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

TITLE_RULES: dict[str, str] = {
    "missing": "title-required",
    "string_type": "title-required",
    "string_too_short": "title-min",
    "string_too_long": "title-max",
}


def add_rule_ids(errors: Sequence[dict[str, Any]], method: str, path: str) -> list[dict[str, Any]]:
    """Return copies of the errors; title errors of POST /tasks gain a `rule` key."""
    result: list[dict[str, Any]] = []
    for error in errors:
        item = dict(error)
        if (
            method == "POST"
            and path == "/tasks"
            and list(item.get("loc", ())) == ["body", "title"]
            and item.get("type") in TITLE_RULES
        ):
            item["rule"] = TITLE_RULES[item["type"]]
        result.append(item)
    return result
