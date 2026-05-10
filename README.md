# devin-superset-remediator

Dockerized local-first automation for turning a GitHub issue labeled `devin-remediate` into a Devin remediation session for `hamzawarraich786-eng/superset`.

The tool can run locally from a simulated GitHub event JSON, or from GitHub Actions in the Superset fork. It reads the issue event, builds a Devin prompt, creates and polls a Devin session when `DRY_RUN=false`, writes JSON and Markdown reports, and can optionally post GitHub issue comments for start, PR-opened, and final progress milestones.

## Two-Repo Setup

There are two repositories in the final architecture:

- Solution repo: `hamzawarraich786-eng/devin-superset-remediator`
- Target repo: `hamzawarraich786-eng/superset`

This repository is the solution repo. It contains the Python remediator, Dockerfile, local simulation event, report writer, issue template, and example GitHub Actions workflow.

The Superset fork is the target repo. Issues, labels, Devin-opened PRs, and the small workflow copied from this repo live there. Do not copy the full remediator source into the Superset fork. The Superset workflow checks out this solution repo, builds the Docker image, and runs the container against the real GitHub issue event payload.

Flow:

1. Create an issue in `hamzawarraich786-eng/superset`.
2. Add the `devin-remediate` label.
3. GitHub Actions in the Superset fork starts.
4. The workflow checks out `hamzawarraich786-eng/devin-superset-remediator`.
5. The workflow builds and runs the Dockerized remediator.
6. The container reads GitHub's event payload.
7. Devin creates work against `hamzawarraich786-eng/superset`.
8. Reports are uploaded as workflow artifacts.
9. If enabled, issue comments are posted for start, PR-opened, and final progress milestones.

## Run Locally

Use Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
cp .env.example .env
```

For a local dry run, keep `.env` like this:

```dotenv
GITHUB_EVENT_PATH=examples/github_issue_event.json
DRY_RUN=true
DEVIN_API_KEY=
DEVIN_ORG_ID=
DEVIN_MAX_ACU_LIMIT=
POLL_INTERVAL_SECONDS=30
MAX_POLL_SECONDS=300
POST_GITHUB_COMMENTS=false
GITHUB_TOKEN=
TARGET_REPO_FULL_NAME=hamzawarraich786-eng/superset
```

Run:

```bash
PYTHONPATH=src python -m remediator.main
```

With `DRY_RUN=true`, no external API calls happen. Expected files:

- `reports/devin-run-<issue-number>.json`
- `reports/devin-run-<issue-number>.md`

To create and poll a real Devin session locally, set:

```dotenv
DRY_RUN=false
DEVIN_API_KEY=your_devin_api_key
DEVIN_ORG_ID=your_devin_org_id
DEVIN_MAX_ACU_LIMIT=5
POLL_INTERVAL_SECONDS=30
MAX_POLL_SECONDS=300
```

The API key is never printed and is not written to reports.

## Run Docker Locally

Build:

```bash
docker build -t devin-superset-remediator .
```

If your local Docker config is wired to a credential helper you do not need for this project, use the clean local build wrapper instead:

```bash
sh scripts/docker-build-local.sh
```

Run with the local example event:

```bash
mkdir -p reports
docker run --env-file .env \
  -v "$(pwd)/examples/github_issue_event.json:/github_event/event.json:ro" \
  -e GITHUB_EVENT_PATH=/github_event/event.json \
  -v "$(pwd)/reports:/app/reports" \
  devin-superset-remediator
```

Inside Docker, reports are written to `/app/reports`, which is mounted to your local `reports/` directory in the command above.

## Run From Real GitHub Issue Label

In the Superset fork, copy:

```text
.github/workflows/devin-remediate.example.yml
```

from this solution repo into:

```text
.github/workflows/devin-remediate.yml
```

Then configure the Superset fork:

1. Add repository secrets:
   - `DEVIN_API_KEY`
   - `DEVIN_ORG_ID`
2. Create labels:
   - `devin-remediate`
   - `type: maintenance`
   - `type: test`
   - `type: docs`
   - `area: developer-experience`
   - `risk: low`
3. Commit the workflow to the Superset fork default branch.
4. Create a GitHub issue in the Superset fork.
5. Add the `devin-remediate` label.
6. Watch the GitHub Actions run.
7. Check issue comments.
8. Check the Devin session.
9. Check any PR opened by Devin.
10. Download the `devin-remediation-reports` artifact.

The workflow also supports `workflow_dispatch` with an optional `issue_number` input. For manual dispatch, provide an issue number so the workflow can synthesize the same issue-labeled event shape for the container.

The example workflow sets `MAX_POLL_SECONDS=1800` so the GitHub Action watches Devin for up to 30 minutes. For local demos, you can use a shorter value in `.env`.

## Configuration

Environment variables:

- `GITHUB_EVENT_PATH`: path to the GitHub event JSON. Required.
- `DRY_RUN`: `true` skips external API calls. Default: `true`.
- `DEVIN_API_KEY`: required when `DRY_RUN=false`.
- `DEVIN_ORG_ID`: required when `DRY_RUN=false`.
- `DEVIN_MAX_ACU_LIMIT`: optional positive integer.
- `POLL_INTERVAL_SECONDS`: polling interval. Default: `30`.
- `MAX_POLL_SECONDS`: local polling window. Default: `300`.
- `POST_GITHUB_COMMENTS`: when `true`, posts issue comments for non-dry-run session milestones.
- `GITHUB_TOKEN`: required only when `POST_GITHUB_COMMENTS=true`.
- `TARGET_REPO_FULL_NAME`: reserved for workflow clarity; the event payload remains the source of truth.

Possible non-dry-run outcomes:

- `devin_session_completed`
- `devin_session_error`
- `devin_session_suspended`
- `devin_pr_opened`
- `devin_session_in_progress`
- `devin_session_created`

## Safety Notes

- `.env` is ignored by git.
- `.env` and `reports/` are excluded from Docker build context.
- `DEVIN_API_KEY` and `GITHUB_TOKEN` are not printed or written to reports.
- The automation does not merge pull requests.
- GitHub comments are best-effort and do not replace report artifacts.
