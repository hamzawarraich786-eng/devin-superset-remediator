from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import IssueEvent


TARGET_LABEL = "devin-remediate"


class EventError(ValueError):
    """Raised when the GitHub event cannot be used for this run."""


class IgnoredEvent(Exception):
    """Raised when a valid GitHub event is intentionally ignored."""


def load_event(path: str) -> dict[str, Any]:
    event_path = Path(path).expanduser()
    if not event_path.exists():
        raise EventError(f"GITHUB_EVENT_PATH does not exist: {event_path}")

    try:
        with event_path.open("r", encoding="utf-8") as event_file:
            data = json.load(event_file)
    except json.JSONDecodeError as exc:
        raise EventError(f"GITHUB_EVENT_PATH is not valid JSON: {event_path}") from exc
    except OSError as exc:
        raise EventError(f"Could not read GITHUB_EVENT_PATH: {event_path}") from exc

    if not isinstance(data, dict):
        raise EventError("GitHub event JSON must be an object.")
    return data


def parse_issue_event(event: dict[str, Any]) -> IssueEvent:
    action = _required_str(event, "action")
    if action != "labeled":
        raise EventError(f"Unsupported event action: {action!r}. Expected 'labeled'.")

    label = _required_str(_required_object(event, "label"), "name")
    if label != TARGET_LABEL:
        raise IgnoredEvent(f"Ignored label {label!r}; expected {TARGET_LABEL!r}.")

    repository = _required_object(event, "repository")
    issue = _required_object(event, "issue")
    sender = _required_object(event, "sender")

    return IssueEvent(
        repo_full_name=_required_str(repository, "full_name"),
        repo_url=_required_str(repository, "html_url"),
        issue_number=_required_int(issue, "number"),
        issue_title=_required_str(issue, "title"),
        issue_body=_optional_str(issue, "body"),
        issue_url=_required_str(issue, "html_url"),
        sender=_required_str(sender, "login"),
        label=label,
    )


def _required_object(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise EventError(f"Missing or invalid object field: {key}")
    return value


def _required_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise EventError(f"Missing or invalid string field: {key}")
    return value


def _optional_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise EventError(f"Invalid string field: {key}")
    return value


def _required_int(data: dict[str, Any], key: str) -> int:
    value = data.get(key)
    if not isinstance(value, int):
        raise EventError(f"Missing or invalid integer field: {key}")
    return value
