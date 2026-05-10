from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IssueEvent:
    repo_full_name: str
    repo_url: str
    issue_number: int
    issue_title: str
    issue_body: str
    issue_url: str
    sender: str
    label: str


@dataclass(frozen=True)
class ReportPaths:
    json_path: str
    markdown_path: str

