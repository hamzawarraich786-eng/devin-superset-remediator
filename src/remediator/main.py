from __future__ import annotations

import os
import sys
import time
from typing import Any, Callable

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:
    from .simple_dotenv import load_dotenv

from .devin_client import (
    DevinApiError,
    build_session_payload,
    create_session,
    get_session,
)
from .event_parser import EventError, IgnoredEvent, load_event, parse_issue_event
from .github_client import GitHubApiError, post_issue_comment
from .prompt_builder import build_prompt
from .report import utc_timestamp, write_reports


def main() -> int:
    load_dotenv()

    event_path = os.getenv("GITHUB_EVENT_PATH")
    if not event_path:
        print(
            "Error: GITHUB_EVENT_PATH is missing. Set it in .env or the shell.",
            file=sys.stderr,
        )
        return 2

    dry_run = _parse_bool(os.getenv("DRY_RUN", "true"))
    post_github_comments = _parse_bool(os.getenv("POST_GITHUB_COMMENTS", "false"))
    github_token = os.getenv("GITHUB_TOKEN", "").strip()

    try:
        event = load_event(event_path)
        issue = parse_issue_event(event)
    except IgnoredEvent as exc:
        print(str(exc))
        return 0
    except EventError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    prompt = build_prompt(issue)
    generated_at = utc_timestamp()
    outcome = "dry_run" if dry_run else "devin_session_created"
    devin_session_id = None
    devin_session_url = None
    devin_create_response = None
    devin_final_response = None
    final_status = None
    final_status_detail = None
    acus_consumed = None
    pull_requests = None
    duration_seconds = None
    devin_created_at = None
    devin_updated_at = None

    if not dry_run:
        api_key = os.getenv("DEVIN_API_KEY", "").strip()
        org_id = os.getenv("DEVIN_ORG_ID", "").strip()
        if not api_key:
            print(
                "Error: DEVIN_API_KEY is required when DRY_RUN=false.",
                file=sys.stderr,
            )
            return 2
        if not org_id:
            print(
                "Error: DEVIN_ORG_ID is required when DRY_RUN=false.",
                file=sys.stderr,
            )
            return 2

        try:
            max_acu_limit = _parse_optional_positive_int(os.getenv("DEVIN_MAX_ACU_LIMIT"))
            poll_interval_seconds = _parse_positive_int(
                os.getenv("POLL_INTERVAL_SECONDS"),
                default=30,
                name="POLL_INTERVAL_SECONDS",
            )
            max_poll_seconds = _parse_positive_int(
                os.getenv("MAX_POLL_SECONDS"),
                default=300,
                name="MAX_POLL_SECONDS",
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        payload = build_session_payload(
            issue,
            prompt=prompt,
            max_acu_limit=max_acu_limit,
        )
        try:
            session = create_session(api_key=api_key, org_id=org_id, payload=payload)
        except DevinApiError as exc:
            if exc.status_code is not None:
                print(f"Error: Devin API returned HTTP {exc.status_code}.", file=sys.stderr)
                if exc.body:
                    print(_redact_secrets(exc.body, [api_key, github_token]), file=sys.stderr)
            else:
                print(f"Error: {exc}", file=sys.stderr)
                if exc.body:
                    print(_redact_secrets(exc.body, [api_key, github_token]), file=sys.stderr)
            return 1

        devin_session_id = session.session_id
        devin_session_url = session.url
        devin_create_response = _redact_secret_from_json(session.raw_response, api_key)
        print(f"Devin session ID: {devin_session_id}")
        print(f"Devin session URL: {devin_session_url}")
        _post_github_comment_if_enabled(
            enabled=post_github_comments,
            token=github_token,
            repo_full_name=issue.repo_full_name,
            issue_number=issue.issue_number,
            body=_build_github_started_comment(
                devin_session_id=devin_session_id,
                devin_session_url=devin_session_url,
            ),
        )
        pr_commenter = (
            lambda new_pull_requests: _post_github_comment_if_enabled(
                enabled=post_github_comments,
                token=github_token,
                repo_full_name=issue.repo_full_name,
                issue_number=issue.issue_number,
                body=_build_github_pr_comment(
                    devin_session_id=devin_session_id,
                    devin_session_url=devin_session_url,
                    pull_requests=new_pull_requests,
                ),
            )
        )

        try:
            poll_result = _poll_session(
                api_key=api_key,
                org_id=org_id,
                session_id=devin_session_id,
                poll_interval_seconds=poll_interval_seconds,
                max_poll_seconds=max_poll_seconds,
                on_new_pull_requests=pr_commenter,
            )
        except DevinApiError as exc:
            if exc.status_code is not None:
                print(f"Error: Devin API returned HTTP {exc.status_code}.", file=sys.stderr)
                if exc.body:
                    print(_redact_secrets(exc.body, [api_key, github_token]), file=sys.stderr)
            else:
                print(f"Error: {exc}", file=sys.stderr)
                if exc.body:
                    print(_redact_secrets(exc.body, [api_key, github_token]), file=sys.stderr)
            return 1

        devin_final_response = _redact_secret_from_json(
            poll_result["final_response"],
            api_key,
        )
        devin_session_id = _optional_str(devin_final_response.get("session_id")) or devin_session_id
        final_status = _optional_str(devin_final_response.get("status"))
        final_status_detail = _optional_str(devin_final_response.get("status_detail"))
        acus_consumed = devin_final_response.get("acus_consumed")
        raw_pull_requests = devin_final_response.get("pull_requests")
        pull_requests = raw_pull_requests if isinstance(raw_pull_requests, list) else []
        duration_seconds = poll_result["duration_seconds"]
        devin_session_url = _optional_str(devin_final_response.get("url")) or devin_session_url
        devin_created_at = devin_final_response.get("created_at")
        devin_updated_at = devin_final_response.get("updated_at")
        outcome = _outcome_for_poll_result(
            status=final_status,
            status_detail=final_status_detail,
            timed_out=bool(poll_result["timed_out"]),
            pull_requests=pull_requests,
        )

    paths = write_reports(
        issue,
        prompt=prompt,
        dry_run=dry_run,
        outcome=outcome,
        generated_at=generated_at,
        devin_session_id=devin_session_id,
        devin_session_url=devin_session_url,
        devin_create_session_response=devin_create_response,
        final_status=final_status,
        final_status_detail=final_status_detail,
        acus_consumed=acus_consumed,
        pull_requests=pull_requests,
        duration_seconds=duration_seconds,
        devin_final_response=devin_final_response,
        devin_created_at=devin_created_at,
        devin_updated_at=devin_updated_at,
    )

    if not dry_run:
        _post_github_comment_if_enabled(
            enabled=post_github_comments,
            token=github_token,
            repo_full_name=issue.repo_full_name,
            issue_number=issue.issue_number,
            body=_build_github_final_comment(
                outcome=outcome,
                devin_session_id=devin_session_id,
                devin_session_url=devin_session_url,
                final_status=final_status,
                final_status_detail=final_status_detail,
                pull_requests=pull_requests or [],
                duration_seconds=duration_seconds,
            ),
        )

    print("Devin Superset Remediator")
    print(f"Outcome: {outcome}")
    print(f"Repository: {issue.repo_full_name}")
    print(f"Issue: #{issue.issue_number} - {issue.issue_title}")
    print(f"Triggered by: {issue.sender} via label {issue.label!r}")
    if final_status or final_status_detail:
        print(f"Final status: {final_status or ''}")
        print(f"Final status detail: {final_status_detail or ''}")
    print(f"Reports: {paths.json_path}, {paths.markdown_path}")
    print()
    print("Devin prompt preview:")
    print("-" * 72)
    print(prompt)

    return 0


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _parse_optional_positive_int(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None

    try:
        parsed = int(value)
    except ValueError:
        raise ValueError("DEVIN_MAX_ACU_LIMIT must be a positive integer when set.") from None

    if parsed <= 0:
        raise ValueError("DEVIN_MAX_ACU_LIMIT must be greater than 0 when set.")
    return parsed


def _parse_positive_int(value: str | None, *, default: int, name: str) -> int:
    if value is None or not value.strip():
        return default

    try:
        parsed = int(value)
    except ValueError:
        raise ValueError(f"{name} must be a positive integer.") from None

    if parsed <= 0:
        raise ValueError(f"{name} must be greater than 0.")
    return parsed


def _poll_session(
    *,
    api_key: str,
    org_id: str,
    session_id: str,
    poll_interval_seconds: int,
    max_poll_seconds: int,
    on_new_pull_requests: Callable[[list[Any]], None] | None = None,
) -> dict[str, Any]:
    print("Polling Devin session...")
    start = time.monotonic()
    deadline = start + max_poll_seconds
    final_response: dict[str, Any] | None = None
    timed_out = False
    seen_pull_request_keys: set[str] = set()

    while True:
        now = time.monotonic()
        if now > deadline:
            timed_out = True
            break

        final_response = get_session(
            session_id,
            api_key=api_key,
            org_id=org_id,
        )
        status = _optional_str(final_response.get("status"))
        status_detail = _optional_str(final_response.get("status_detail"))
        acus_consumed = final_response.get("acus_consumed")
        pull_requests = _pull_requests_from_response(final_response)
        print(
            "status={status} status_detail={status_detail} acus_consumed={acus}".format(
                status=status or "",
                status_detail=status_detail or "",
                acus="" if acus_consumed is None else acus_consumed,
            )
        )
        new_pull_requests = []
        for pull_request in pull_requests:
            pull_request_key = _pull_request_key(pull_request)
            if pull_request_key not in seen_pull_request_keys:
                seen_pull_request_keys.add(pull_request_key)
                new_pull_requests.append(pull_request)
        if new_pull_requests and on_new_pull_requests is not None:
            print(f"Detected {len(new_pull_requests)} new pull request(s).")
            on_new_pull_requests(new_pull_requests)

        if _is_terminal_session(status=status, status_detail=status_detail):
            break

        remaining_seconds = deadline - time.monotonic()
        if remaining_seconds <= 0:
            timed_out = True
            break
        time.sleep(min(poll_interval_seconds, remaining_seconds))

    duration_seconds = round(time.monotonic() - start, 2)
    return {
        "final_response": final_response or {},
        "timed_out": timed_out,
        "duration_seconds": duration_seconds,
    }


def _is_terminal_session(*, status: str | None, status_detail: str | None) -> bool:
    return status in {"exit", "error", "suspended"} or status_detail == "finished"


def _outcome_for_poll_result(
    *,
    status: str | None,
    status_detail: str | None,
    timed_out: bool,
    pull_requests: list[Any] | None,
) -> str:
    if status == "error":
        return "devin_session_error"
    if status == "suspended":
        return "devin_session_suspended"
    if _is_terminal_session(status=status, status_detail=status_detail):
        return "devin_session_completed"
    if timed_out and pull_requests:
        return "devin_pr_opened"
    if timed_out:
        return "devin_session_in_progress"
    return "devin_session_created"


def _optional_str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _pull_requests_from_response(response: dict[str, Any]) -> list[Any]:
    pull_requests = response.get("pull_requests")
    return pull_requests if isinstance(pull_requests, list) else []


def _pull_request_key(pull_request: Any) -> str:
    if isinstance(pull_request, dict):
        url = pull_request.get("pr_url") or pull_request.get("url")
        if isinstance(url, str) and url:
            return url
        return repr(sorted(pull_request.items()))
    return repr(pull_request)


def _redact_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def _redact_secrets(text: str, secrets: list[str]) -> str:
    redacted = text
    for secret in secrets:
        redacted = _redact_secret(redacted, secret)
    return redacted


def _redact_secret_from_json(value: Any, secret: str) -> Any:
    if isinstance(value, str):
        return _redact_secret(value, secret)
    if isinstance(value, list):
        return [_redact_secret_from_json(item, secret) for item in value]
    if isinstance(value, dict):
        return {
            key: _redact_secret_from_json(item, secret)
            for key, item in value.items()
        }
    return value


def _post_github_comment_if_enabled(
    *,
    enabled: bool,
    token: str,
    repo_full_name: str,
    issue_number: int,
    body: str,
) -> None:
    if not enabled:
        return
    if not token:
        print(
            "Warning: POST_GITHUB_COMMENTS=true but GITHUB_TOKEN is missing; skipping issue comment.",
            file=sys.stderr,
        )
        return

    try:
        post_issue_comment(
            token=token,
            repo_full_name=repo_full_name,
            issue_number=issue_number,
            body=body,
        )
        print("Posted GitHub issue comment.")
    except GitHubApiError as exc:
        print(f"Warning: could not post GitHub issue comment: {exc}", file=sys.stderr)
        if exc.status_code is not None:
            print(f"GitHub API status: {exc.status_code}", file=sys.stderr)
        if exc.body:
            print(_redact_secrets(exc.body, [token]), file=sys.stderr)


def _build_github_started_comment(
    *,
    devin_session_id: str | None,
    devin_session_url: str | None,
) -> str:
    session = devin_session_id or "unknown"
    if devin_session_url:
        session = f"[{session}]({devin_session_url})"

    return "\n".join(
        [
            "## Devin remediation started",
            "",
            f"- **Session:** {session}",
            "- **Status:** `created`",
            "",
            "I will post milestone updates when a PR appears and a final update when this polling window ends.",
            "This automation does not merge pull requests.",
        ]
    )


def _build_github_pr_comment(
    *,
    devin_session_id: str | None,
    devin_session_url: str | None,
    pull_requests: list[Any],
) -> str:
    session = devin_session_id or "unknown"
    if devin_session_url:
        session = f"[{session}]({devin_session_url})"

    lines = [
        "## Devin opened a pull request",
        "",
        f"- **Session:** {session}",
        "- **Status:** `pull request opened`",
        "- **Pull requests:**",
    ]
    lines.extend(f"  - {item}" for item in _format_github_pull_requests(pull_requests))
    lines.extend(
        [
            "",
            "Devin may continue refining or validating the change. I will post a final update when this polling window ends.",
            "This automation does not merge pull requests.",
        ]
    )
    return "\n".join(lines)


def _build_github_final_comment(
    *,
    outcome: str,
    devin_session_id: str | None,
    devin_session_url: str | None,
    final_status: str | None,
    final_status_detail: str | None,
    pull_requests: list[Any],
    duration_seconds: int | float | None,
) -> str:
    session = devin_session_id or "unknown"
    if devin_session_url:
        session = f"[{session}]({devin_session_url})"

    lines = [
        _github_final_heading(outcome),
        "",
        f"- **Outcome:** `{_github_outcome_label(outcome)}`",
        f"- **Session:** {session}",
        f"- **Final status:** `{final_status or ''}`",
        f"- **Status detail:** `{final_status_detail or ''}`",
        f"- **Duration:** `{'' if duration_seconds is None else f'{duration_seconds}s'}`",
    ]

    if pull_requests:
        lines.append("- **Pull requests:**")
        lines.extend(f"  - {item}" for item in _format_github_pull_requests(pull_requests))
    else:
        lines.append("- **Pull requests:** none reported")

    lines.extend(
        [
            "",
            "Reports are available in the GitHub Actions artifact for this run.",
            "This automation does not merge pull requests.",
        ]
    )
    return "\n".join(lines)


def _format_github_pull_requests(pull_requests: list[Any]) -> list[str]:
    formatted = []
    for pull_request in pull_requests:
        if isinstance(pull_request, dict):
            url = pull_request.get("pr_url") or pull_request.get("url")
            state = pull_request.get("pr_state") or pull_request.get("state") or "unknown"
            if isinstance(url, str) and url:
                formatted.append(f"[{state}]({url})")
            else:
                formatted.append(f"`{pull_request}`")
        else:
            formatted.append(f"`{pull_request}`")
    return formatted


def _github_final_heading(outcome: str) -> str:
    if outcome in {"devin_pr_opened", "devin_session_in_progress"}:
        return "## Devin remediation progress update"
    return "## Devin remediation final update"


def _github_outcome_label(outcome: str) -> str:
    labels = {
        "devin_pr_opened": "PR opened; Devin still working",
        "devin_session_in_progress": "Devin still working; polling window ended",
        "devin_session_completed": "Completed",
        "devin_session_error": "Error",
        "devin_session_suspended": "Suspended",
        "devin_session_created": "Session created",
    }
    return labels.get(outcome, outcome)


if __name__ == "__main__":
    raise SystemExit(main())
