from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import IssueEvent, ReportPaths


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat()


def write_reports(
    issue: IssueEvent,
    *,
    prompt: str,
    dry_run: bool,
    outcome: str,
    generated_at: str,
    devin_session_id: str | None = None,
    devin_session_url: str | None = None,
    devin_create_session_response: dict[str, Any] | None = None,
    final_status: str | None = None,
    final_status_detail: str | None = None,
    acus_consumed: int | float | None = None,
    pull_requests: list[Any] | None = None,
    duration_seconds: int | float | None = None,
    devin_final_response: dict[str, Any] | None = None,
    devin_created_at: int | str | None = None,
    devin_updated_at: int | str | None = None,
    reports_dir: str = "reports",
) -> ReportPaths:
    output_dir = Path(reports_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / f"devin-run-{issue.issue_number}.json"
    markdown_path = output_dir / f"devin-run-{issue.issue_number}.md"

    payload = {
        "repo_full_name": issue.repo_full_name,
        "repo_url": issue.repo_url,
        "issue_number": issue.issue_number,
        "issue_title": issue.issue_title,
        "issue_url": issue.issue_url,
        "sender": issue.sender,
        "label": issue.label,
        "dry_run": dry_run,
        "outcome": outcome,
        "generated_at": generated_at,
        "prompt": prompt,
    }
    if devin_session_id is not None:
        payload["devin_session_id"] = devin_session_id
    if devin_session_url is not None:
        payload["devin_session_url"] = devin_session_url
    if devin_create_session_response is not None:
        payload["devin_create_session_response"] = devin_create_session_response
    if final_status is not None:
        payload["final_status"] = final_status
    if final_status_detail is not None:
        payload["final_status_detail"] = final_status_detail
    if acus_consumed is not None:
        payload["acus_consumed"] = acus_consumed
    if pull_requests is not None:
        payload["pull_requests"] = pull_requests
    if duration_seconds is not None:
        payload["duration_seconds"] = duration_seconds
    if devin_final_response is not None:
        payload["devin_final_response"] = devin_final_response
    if devin_created_at is not None:
        payload["devin_created_at"] = devin_created_at
    if devin_updated_at is not None:
        payload["devin_updated_at"] = devin_updated_at

    with json_path.open("w", encoding="utf-8") as json_file:
        json.dump(payload, json_file, indent=2)
        json_file.write("\n")

    markdown_path.write_text(
        _render_markdown(
            issue,
            prompt=prompt,
            dry_run=dry_run,
            outcome=outcome,
            generated_at=generated_at,
            devin_session_id=devin_session_id,
            devin_session_url=devin_session_url,
            devin_create_session_response=devin_create_session_response,
            final_status=final_status,
            final_status_detail=final_status_detail,
            acus_consumed=acus_consumed,
            pull_requests=pull_requests,
            duration_seconds=duration_seconds,
            devin_final_response=devin_final_response,
            devin_created_at=devin_created_at,
            devin_updated_at=devin_updated_at,
        ),
        encoding="utf-8",
    )

    return ReportPaths(json_path=str(json_path), markdown_path=str(markdown_path))


def _render_markdown(
    issue: IssueEvent,
    *,
    prompt: str,
    dry_run: bool,
    outcome: str,
    generated_at: str,
    devin_session_id: str | None,
    devin_session_url: str | None,
    devin_create_session_response: dict[str, Any] | None,
    final_status: str | None,
    final_status_detail: str | None,
    acus_consumed: int | float | None,
    pull_requests: list[Any] | None,
    duration_seconds: int | float | None,
    devin_final_response: dict[str, Any] | None,
    devin_created_at: int | str | None,
    devin_updated_at: int | str | None,
) -> str:
    title = "Devin Remediation Dry Run" if dry_run else "Devin Remediation Run"
    status_heading = "Dry-Run Status" if dry_run else "Run Status"
    devin_section = _render_devin_summary(
        issue,
        outcome=outcome,
        devin_session_id=devin_session_id,
        devin_session_url=devin_session_url,
        final_status=final_status,
        final_status_detail=final_status_detail,
        acus_consumed=acus_consumed,
        pull_requests=pull_requests,
        duration_seconds=duration_seconds,
        devin_created_at=devin_created_at,
        devin_updated_at=devin_updated_at,
    )
    raw_sections = ""
    if devin_create_session_response is not None:
        raw_response = json.dumps(devin_create_session_response or {}, indent=2)
        raw_sections += f"""

## Raw Create Session Response

```json
{raw_response}
```"""
    if devin_final_response is not None:
        raw_final_response = json.dumps(devin_final_response or {}, indent=2)
        raw_sections += f"""

## Raw Final Session Response

```json
{raw_final_response}
```"""
    extra_section = f"\n\n{devin_section}{raw_sections}" if devin_section or raw_sections else ""

    return f"""# {title}

## Repo

- **Name:** {issue.repo_full_name}
- **URL:** {issue.repo_url}

## Issue

- **Number:** #{issue.issue_number}
- **Title:** {issue.issue_title}
- **URL:** {issue.issue_url}

## Trigger

- **Sender:** {issue.sender}
- **Label:** {issue.label}

## {status_heading}

- **Dry run:** {str(dry_run).lower()}
- **Outcome:** {outcome}{extra_section}

## Prompt Preview

```text
{prompt}
```

## Generated

{generated_at}
"""


def _render_devin_summary(
    issue: IssueEvent,
    *,
    outcome: str,
    devin_session_id: str | None,
    devin_session_url: str | None,
    final_status: str | None,
    final_status_detail: str | None,
    acus_consumed: int | float | None,
    pull_requests: list[Any] | None,
    duration_seconds: int | float | None,
    devin_created_at: int | str | None,
    devin_updated_at: int | str | None,
) -> str:
    if not any(
        value is not None
        for value in (
            devin_session_id,
            devin_session_url,
            final_status,
            final_status_detail,
            acus_consumed,
            pull_requests,
            duration_seconds,
            devin_created_at,
            devin_updated_at,
        )
    ):
        return ""

    session = devin_session_id or ""
    if devin_session_url:
        session = f"[{session or devin_session_url}]({devin_session_url})"

    rows = [
        ("Repo", f"[{issue.repo_full_name}]({issue.repo_url})"),
        ("Issue", f"[#{issue.issue_number}: {_escape_table(issue.issue_title)}]({issue.issue_url})"),
        ("Devin session", session),
        ("Final status", final_status or ""),
        ("Status detail", final_status_detail or ""),
        ("Pull requests", _format_pull_requests(pull_requests or [])),
        ("ACUs consumed", "" if acus_consumed is None else str(acus_consumed)),
        ("Duration", "" if duration_seconds is None else f"{duration_seconds}s"),
        ("Outcome", outcome),
    ]

    lines = [
        "## Devin Session Summary",
        "",
        "| Field | Value |",
        "| --- | --- |",
    ]
    lines.extend(f"| {label} | {value} |" for label, value in rows)
    return "\n".join(lines)


def _format_pull_requests(pull_requests: list[Any]) -> str:
    if not pull_requests:
        return ""

    formatted = []
    for pull_request in pull_requests:
        if isinstance(pull_request, dict):
            url = pull_request.get("pr_url") or pull_request.get("url")
            state = pull_request.get("pr_state") or pull_request.get("state")
            if isinstance(url, str) and url:
                label = state if isinstance(state, str) and state else url
                formatted.append(f"[{_escape_table(label)}]({url})")
            else:
                formatted.append(_escape_table(json.dumps(pull_request, sort_keys=True)))
        else:
            formatted.append(_escape_table(str(pull_request)))
    return "<br>".join(formatted)


def _escape_table(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")
