from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import IssueEvent


DEVIN_API_BASE_URL = "https://api.devin.ai"
DEVIN_TARGET_REPO = "github.com/hamzawarraich786-eng/superset"


@dataclass(frozen=True)
class DevinSession:
    session_id: str
    url: str
    raw_response: dict[str, Any]


class DevinApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, body: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


def build_session_title(issue: IssueEvent) -> str:
    base_title = f"Remediate #{issue.issue_number}: {issue.issue_title}"
    return base_title[:120]


def build_session_payload(
    issue: IssueEvent,
    *,
    prompt: str,
    max_acu_limit: int | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "prompt": prompt,
        "title": build_session_title(issue),
        "repos": [DEVIN_TARGET_REPO],
        "tags": [
            "takehome",
            "superset",
            "devin-remediate",
            f"issue-{issue.issue_number}",
        ],
    }
    if max_acu_limit is not None:
        payload["max_acu_limit"] = max_acu_limit
    return payload


def create_session(
    *,
    api_key: str,
    org_id: str,
    payload: dict[str, Any],
    timeout_seconds: int = 30,
) -> DevinSession:
    url = f"{DEVIN_API_BASE_URL}/v3/organizations/{org_id}/sessions"
    raw_response = _request_json(
        url=url,
        api_key=api_key,
        method="POST",
        payload=payload,
        timeout_seconds=timeout_seconds,
    )

    session_id = raw_response.get("session_id")
    session_url = raw_response.get("url")
    response_body = json.dumps(raw_response)
    if not isinstance(session_id, str) or not session_id:
        raise DevinApiError("Devin API response did not include session_id.", body=response_body)
    if not isinstance(session_url, str) or not session_url:
        raise DevinApiError("Devin API response did not include url.", body=response_body)

    return DevinSession(
        session_id=session_id,
        url=session_url,
        raw_response=raw_response,
    )


def get_session(
    session_id: str,
    *,
    api_key: str,
    org_id: str,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    url = f"{DEVIN_API_BASE_URL}/v3/organizations/{org_id}/sessions/{session_id}"
    return _request_json(
        url=url,
        api_key=api_key,
        method="GET",
        timeout_seconds=timeout_seconds,
    )


def _request_json(
    *,
    url: str,
    api_key: str,
    method: str,
    payload: dict[str, Any] | None = None,
    timeout_seconds: int,
) -> dict[str, Any]:
    body = None
    headers = {"Authorization": f"Bearer {api_key}"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(url, data=body, method=method, headers=headers)

    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            response_body = response.read().decode("utf-8")
            status_code = response.status
    except HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise DevinApiError(
            "Devin API returned a non-success response.",
            status_code=exc.code,
            body=error_body,
        ) from exc
    except URLError as exc:
        raise DevinApiError(f"Could not connect to Devin API: {exc.reason}") from exc

    if status_code < 200 or status_code >= 300:
        raise DevinApiError(
            "Devin API returned a non-success response.",
            status_code=status_code,
            body=response_body,
        )

    try:
        data = json.loads(response_body)
    except json.JSONDecodeError as exc:
        raise DevinApiError("Devin API returned invalid JSON.", body=response_body) from exc

    if not isinstance(data, dict):
        raise DevinApiError("Devin API returned an unexpected response shape.", body=response_body)
    return data
