from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


GITHUB_API_BASE_URL = "https://api.github.com"


class GitHubApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, body: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


def post_issue_comment(
    *,
    token: str,
    repo_full_name: str,
    issue_number: int,
    body: str,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    url = f"{GITHUB_API_BASE_URL}/repos/{repo_full_name}/issues/{issue_number}/comments"
    payload = json.dumps({"body": body}).encode("utf-8")
    request = Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )

    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            response_body = response.read().decode("utf-8")
            status_code = response.status
    except HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise GitHubApiError(
            "GitHub API returned a non-success response.",
            status_code=exc.code,
            body=error_body,
        ) from exc
    except URLError as exc:
        raise GitHubApiError(f"Could not connect to GitHub API: {exc.reason}") from exc

    if status_code < 200 or status_code >= 300:
        raise GitHubApiError(
            "GitHub API returned a non-success response.",
            status_code=status_code,
            body=response_body,
        )

    try:
        data = json.loads(response_body)
    except json.JSONDecodeError as exc:
        raise GitHubApiError("GitHub API returned invalid JSON.", body=response_body) from exc

    if not isinstance(data, dict):
        raise GitHubApiError("GitHub API returned an unexpected response shape.", body=response_body)
    return data

