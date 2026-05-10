from __future__ import annotations

from textwrap import dedent

from .models import IssueEvent


def build_prompt(issue: IssueEvent) -> str:
    body = issue.issue_body.strip() or "(No issue body provided.)"

    header = dedent(
        f"""
        You are remediating a GitHub issue in a Superset fork.

        Repository:
        - Name: {issue.repo_full_name}
        - URL: {issue.repo_url}

        Issue:
        - Number: #{issue.issue_number}
        - Title: {issue.issue_title}
        - URL: {issue.issue_url}

        Issue body:
        """
    ).strip()
    instructions = dedent(
        """
        Instructions:
        1. Inspect the repository before changing code. Understand the local conventions and the narrowest path to address this issue.
        2. Make the smallest safe change that satisfies the issue and keeps the diff reviewable.
        3. Run narrow validation that is appropriate for the files touched. Prefer targeted tests, lint, type checks, dependency checks, or focused build commands over broad validation.
        4. Open a pull request against the repository after the change is ready.
        5. Do not merge the pull request.
        6. Include these sections in the pull request description: Summary, Files Changed, Validation, Risks, and Follow-ups.
        7. If you are blocked, report the blocker clearly, including what you tried, what failed, and what information or access is needed.
        """
    ).strip()

    return f"{header}\n{body}\n\n{instructions}"
