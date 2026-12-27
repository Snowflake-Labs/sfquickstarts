#!/usr/bin/env python3
"""Derive the deploy context from the workflow_run event and the GitHub API.

The validate workflow runs against pull request code, so every file it uploads is
attacker-controlled. Nothing here takes an identifier from that artifact: the head
SHA comes from the event payload, the pull request number from an API lookup of
that SHA, and the work list from the pull request's own file list. The artifact is
consulted only for the language annotation and the validation verdict, neither of
which can introduce a name the API did not already return.

Environment:
    GITHUB_TOKEN        token used for the API lookups
    GITHUB_REPOSITORY   owner/repo of the base repository
    GITHUB_EVENT_PATH   path to the workflow_run event payload
    ARTIFACT_DIR        directory the validation artifact was downloaded into
"""

from __future__ import annotations

import dataclasses
import json
import os
import sys
from pathlib import Path
from typing import Any

from lib import gh, gha, validate

QUICKSTART_PREFIX = "site/sfguides/src/"
JOURNEY_PREFIX = "journeys/"
IMAGE_ASSETS_SEGMENT = "/assets/"
RESULTS_FILENAME = "validation-results.json"

# journeys/<area>/<guide>/<file>: fewer separators than this and there is no
# guide folder to name, so the path is not a journey guide we can stage.
MIN_JOURNEY_DEPTH = 2

# Staging a guide costs roughly two minutes, nearly all of it waiting on AEM, and
# the jobs run one at a time. Past this many guides a pull request would hold the
# author at a preview for longer than the review itself, so it is staged for none
# of them and reviewed from the diff instead.
MAX_STAGED_GUIDES = 3


class ContextError(RuntimeError):
    """The deploy context could not be established."""


@dataclasses.dataclass(frozen=True)
class Resolved:
    """What the API and the artifact say about the commit being deployed."""

    number: int | None
    head_sha: str
    same_repo: bool
    passed: bool
    languages: dict[str, str]


@dataclasses.dataclass(frozen=True)
class WorkflowHead:
    """Trusted source identity of the commit from the workflow_run event."""

    sha: str
    branch: str
    repository: str


def _warn(message: str) -> None:
    print(f"::warning::{message}")


def load_event() -> dict[str, Any]:
    """Return the workflow_run event payload."""
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        msg = "GITHUB_EVENT_PATH is not set"
        raise ContextError(msg)
    data = json.loads(Path(event_path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        msg = "event payload is not a JSON object"
        raise ContextError(msg)
    return data


def read_workflow_head(event: dict[str, Any]) -> WorkflowHead:
    """Return the triggering run's source identity, asserting it came from a PR."""
    run = event.get("workflow_run")
    if not isinstance(run, dict):
        msg = "event payload has no workflow_run object"
        raise ContextError(msg)
    if run.get("event") != "pull_request":
        msg = f"triggering run was not a pull_request: {run.get('event')!r}"
        raise ContextError(msg)
    branch = run.get("head_branch")
    if not isinstance(branch, str) or not branch:
        msg = f"workflow head branch is invalid: {branch!r}"
        raise ContextError(msg)
    repository = run.get("head_repository")
    if not isinstance(repository, dict):
        msg = "workflow run has no head_repository object"
        raise ContextError(msg)
    return WorkflowHead(
        sha=validate.sha40(run.get("head_sha")),
        branch=branch,
        repository=validate.repo_full_name(repository.get("full_name")),
    )


def _matches_workflow_head(entry: dict[str, Any], repo: str, source: WorkflowHead) -> bool:
    """Whether an API pull request exactly matches the trusted workflow source."""
    head = entry.get("head")
    head_repo = head.get("repo") if isinstance(head, dict) else None
    base = entry.get("base")
    base_repo = base.get("repo") if isinstance(base, dict) else None
    return (
        entry.get("state") == "open"
        and isinstance(head, dict)
        and head.get("sha") == source.sha
        and head.get("ref") == source.branch
        and isinstance(head_repo, dict)
        and isinstance(head_repo.get("full_name"), str)
        and head_repo["full_name"].casefold() == source.repository.casefold()
        and isinstance(base_repo, dict)
        and isinstance(base_repo.get("full_name"), str)
        and base_repo["full_name"].casefold() == repo.casefold()
    )


def find_pull_request(client: gh.GitHub, repo: str, source: WorkflowHead) -> dict[str, Any] | None:
    """Return the single open PR matching the workflow run's source.

    `workflow_run.pull_requests` is empty for forks, and the base repository's
    commit-to-pulls endpoint cannot see commits that exist only in a fork. Querying
    open PRs by source owner and branch works for both fork and same-repository
    branches. SHA, repository, branch, and base repository are then matched exactly
    so a shared commit or branch name cannot select a different PR.
    """
    source_owner = source.repository.split("/", 1)[0]
    candidates = client.paginate(
        f"/repos/{repo}/pulls",
        {"state": "open", "head": f"{source_owner}:{source.branch}", "per_page": 100},
    )

    matches = [
        entry
        for entry in candidates
        if isinstance(entry, dict) and _matches_workflow_head(entry, repo, source)
    ]
    numbers = {validate.pr_number(entry["number"]) for entry in matches}
    if len(numbers) != 1:
        _warn(f"expected exactly one open PR for {source.sha}, found {len(numbers)}")
        return None
    return matches[0]


def from_same_repo(pull: dict[str, Any], repo: str) -> bool:
    """Whether the pull request's head branch lives in the base repository.

    This is what the staging gate turns on, because pushing a branch to the base
    repository already requires write access, while opening a fork pull request
    requires nothing. Anything that does not clearly say "same repository" counts
    as a fork: a deleted fork reports no head repository at all.
    """
    head = pull.get("head")
    head_repo = head.get("repo") if isinstance(head, dict) else None
    full_name = head_repo.get("full_name") if isinstance(head_repo, dict) else None
    return isinstance(full_name, str) and full_name.casefold() == repo.casefold()


def changed_paths(client: gh.GitHub, repo: str, number: int) -> tuple[list[str], list[str]]:
    """Return the paths the pull request leaves in place, then those it removes."""
    entries = client.paginate(f"/repos/{repo}/pulls/{number}/files", {"per_page": 100})
    present: list[str] = []
    removed: list[str] = []
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("filename"), str):
            bucket = removed if entry.get("status") == "removed" else present
            bucket.append(entry["filename"])
    return present, removed


def _accept(path: str) -> str | None:
    """Return the path if it is a content path we are willing to act on.

    Paths outside the content directories are ordinary unrelated edits, so they are
    dropped quietly. Only a path that looks like content but fails the allowlist is
    worth surfacing.
    """
    if not path.startswith(validate.CONTENT_PREFIXES) or "/_" in path:
        return None
    try:
        return validate.repo_path(path)
    except validate.ValidationError as exc:
        _warn(f"skipping path: {exc}")
        return None


def _quickstart_name(path: str) -> str | None:
    remainder = path[len(QUICKSTART_PREFIX) :]
    if "/" not in remainder:
        return None
    try:
        return validate.guide_name(remainder.split("/", 1)[0])
    except validate.ValidationError as exc:
        _warn(f"skipping quickstart: {exc}")
        return None


def _journey_guide(path: str) -> dict[str, str] | None:
    if path.count("/") < MIN_JOURNEY_DEPTH:
        _warn(f"skipping journey guide at unexpected depth: {path}")
        return None
    source_path = path.rsplit("/", 1)[0]
    try:
        return {
            "name": validate.guide_name(source_path.rsplit("/", 1)[-1]),
            "source_path": validate.repo_path(source_path),
        }
    except validate.ValidationError as exc:
        _warn(f"skipping journey guide: {exc}")
        return None


def classify(paths: list[str]) -> dict[str, Any]:
    """Group the changed paths into the units of work the deploy jobs act on."""
    quickstarts: set[str] = set()
    sidebar_files: set[str] = set()
    journey_guides: dict[str, str] = {}
    markdown_count = 0

    for raw in paths:
        path = _accept(raw)
        if path is None:
            continue
        if path.startswith(QUICKSTART_PREFIX):
            name = _quickstart_name(path)
            if name is None:
                continue
            quickstarts.add(name)
            if path.endswith(".md") and IMAGE_ASSETS_SEGMENT not in path:
                markdown_count += 1
        elif path.startswith(JOURNEY_PREFIX) and path.endswith(".json"):
            sidebar_files.add(path)
        elif path.startswith(JOURNEY_PREFIX) and path.endswith(".md"):
            guide = _journey_guide(path)
            if guide is not None:
                journey_guides[guide["source_path"]] = guide["name"]

    return {
        "quickstarts": sorted(quickstarts),
        "sidebar_files": sorted(sidebar_files),
        "journey_guides": [
            {"name": name, "source_path": source} for source, name in sorted(journey_guides.items())
        ],
        "markdown_count": markdown_count,
    }


def has_content(work: dict[str, Any]) -> bool:
    """Whether any classified path was a quickstart, sidebar or journey guide."""
    return bool(work["quickstarts"] or work["sidebar_files"] or work["journey_guides"])


def _language_map(data: dict[str, Any]) -> dict[str, str]:
    languages: dict[str, str] = {}
    entries = data.get("quickstart_names_json")
    if not isinstance(entries, list):
        return languages
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        try:
            languages[validate.guide_name(entry.get("name"))] = validate.language(
                entry.get("language")
            )
        except validate.ValidationError:
            continue
    return languages


def _read_json(path: Path) -> gh.Json:
    """Return the parsed contents of `path`, or None if it cannot be read."""
    if not path.is_file():
        _warn(f"{path.name} missing from the artifact")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _warn(f"{path.name} could not be read: {exc}")
        return None


def _load_results(artifact_dir: Path, head_sha: str) -> dict[str, Any] | None:
    """Return the artifact's results object, or None if it is unusable."""
    data = _read_json(artifact_dir / RESULTS_FILENAME)
    if not isinstance(data, dict):
        if data is not None:
            _warn(f"{RESULTS_FILENAME} is not a JSON object")
        return None
    if data.get("head_sha") != head_sha:
        _warn(f"{RESULTS_FILENAME} describes a different commit; discarding it")
        return None
    return data


def read_artifact(artifact_dir: Path, head_sha: str) -> tuple[bool, dict[str, str]]:
    """Return the validation verdict and language annotations from the artifact.

    Anything missing, malformed, or describing a different commit is discarded and
    reported as a failed verdict, so staging is skipped rather than run blind.
    """
    data = _load_results(artifact_dir, head_sha)
    if data is None:
        return False, {}
    return data.get("all_validations_passed") is True, _language_map(data)


def emit(resolved: Resolved, work: dict[str, Any], *, relevant: bool) -> None:
    """Publish the resolved context as step outputs."""
    quickstarts = [
        {"name": name, "language": resolved.languages.get(name, validate.DEFAULT_LANGUAGE)}
        for name in work["quickstarts"]
    ]

    # Quickstarts and journey guides each cost a staging job, so the limit is on
    # the two together rather than on either list alone.
    guide_count = len(quickstarts) + len(work["journey_guides"])
    stage_guides = guide_count <= MAX_STAGED_GUIDES

    gha.set_output("pr_number", resolved.number or 0)
    gha.set_output("head_sha", resolved.head_sha)
    gha.set_output("same_repo", resolved.same_repo)
    gha.set_output("has_relevant_changes", relevant)
    gha.set_output("all_validations_passed", resolved.passed)
    gha.set_output("md_file_count", work["markdown_count"])
    gha.set_output("guide_count", guide_count)
    gha.set_output("stage_guides", stage_guides)
    gha.set_output("has_sidebar_changes", bool(work["sidebar_files"]))
    gha.set_output("has_journey_guides", bool(work["journey_guides"]))
    gha.set_json_output("quickstart_names_json", quickstarts)
    gha.set_json_output("sidebar_json_files", work["sidebar_files"])
    gha.set_json_output("journey_guides_json", work["journey_guides"])

    number = resolved.number
    print(f"PR:                     {f'#{number}' if number else 'none (skipping)'}")
    print(f"head_sha:               {resolved.head_sha}")
    print(f"same_repo:              {resolved.same_repo}")
    print(f"all_validations_passed: {resolved.passed}")
    print(f"quickstarts:            {[q['name'] for q in quickstarts]}")
    print(f"sidebar files:          {work['sidebar_files']}")
    print(f"journey guides:         {[g['name'] for g in work['journey_guides']]}")
    print(f"guides to stage:        {guide_count if stage_guides else 0} of {guide_count}")
    if not stage_guides:
        print(f"::notice::staging is skipped above {MAX_STAGED_GUIDES} guides")


def main() -> int:
    """Resolve the context, or emit an empty one so every deploy job skips."""
    empty: dict[str, Any] = {
        "quickstarts": [],
        "sidebar_files": [],
        "journey_guides": [],
        "markdown_count": 0,
    }

    repo = validate.repo_full_name(os.environ.get("GITHUB_REPOSITORY"))
    artifact_dir = Path(os.environ.get("ARTIFACT_DIR", "artifact"))
    source = read_workflow_head(load_event())

    client = gh.GitHub(os.environ.get("GITHUB_TOKEN", ""))
    pull = find_pull_request(client, repo, source)
    if pull is None:
        unresolved = Resolved(None, source.sha, same_repo=False, passed=False, languages={})
        emit(unresolved, empty, relevant=False)
        return 0

    number = validate.pr_number(pull["number"])
    present, removed = changed_paths(client, repo, number)
    work = classify(present)
    # Removed content is never staged, but the required status must still be written.
    relevant = has_content(work) or has_content(classify(removed))
    passed, languages = read_artifact(artifact_dir, source.sha)
    resolved = Resolved(
        number,
        source.sha,
        same_repo=from_same_repo(pull, repo),
        passed=passed,
        languages=languages,
    )
    emit(resolved, work, relevant=relevant)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ContextError, gh.GitHubError, validate.ValidationError) as error:
        print(f"::error::{error}", file=sys.stderr)
        sys.exit(1)
