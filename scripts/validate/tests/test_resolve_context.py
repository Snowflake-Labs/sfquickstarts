"""Tests for resolving staging deploy context for same-repository and fork PRs."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "deploy")]

import resolve_context  # noqa: E402

from lib import gh, gha  # noqa: E402

BASE_REPO = "Snowflake-Labs/sfquickstarts"
FORK_REPO = "contributor/sfquickstarts"
SHA = "a" * 40


class _GitHub(gh.GitHub):
    def __init__(self, entries: list[gh.Json]) -> None:
        self.entries = entries
        self.requests: list[tuple[str, dict[str, str | int] | None]] = []

    def paginate(self, path: str, params: dict[str, str | int] | None = None) -> list[gh.Json]:
        self.requests.append((path, params))
        return self.entries


def pull(
    number: int,
    *,
    sha: str = SHA,
    branch: str = "feature",
    repository: str = FORK_REPO,
    base_repository: str = BASE_REPO,
) -> dict[str, Any]:
    return {
        "number": number,
        "state": "open",
        "head": {
            "sha": sha,
            "ref": branch,
            "repo": {"full_name": repository},
        },
        "base": {"repo": {"full_name": base_repository}},
    }


class ResolveContextTest(unittest.TestCase):
    def source(
        self,
        *,
        sha: str = SHA,
        branch: str = "feature",
        repository: str = FORK_REPO,
    ) -> resolve_context.WorkflowHead:
        return resolve_context.WorkflowHead(sha, branch, repository)

    def test_reads_complete_source_identity_from_workflow_run(self) -> None:
        event = {
            "workflow_run": {
                "event": "pull_request",
                "head_sha": SHA,
                "head_branch": "feature",
                "head_repository": {"full_name": FORK_REPO},
            }
        }

        source = resolve_context.read_workflow_head(event)

        self.assertEqual(source, self.source())

    def test_resolves_fork_pr_by_owner_and_branch(self) -> None:
        client = _GitHub([pull(3784)])

        result = resolve_context.find_pull_request(client, BASE_REPO, self.source())

        self.assertEqual(result, pull(3784))
        self.assertEqual(
            client.requests,
            [
                (
                    f"/repos/{BASE_REPO}/pulls",
                    {"state": "open", "head": "contributor:feature", "per_page": 100},
                )
            ],
        )

    def test_resolves_same_repository_pr(self) -> None:
        source = self.source(repository=BASE_REPO)
        client = _GitHub([pull(3732, repository=BASE_REPO)])

        result = resolve_context.find_pull_request(client, BASE_REPO, source)

        self.assertEqual(result, pull(3732, repository=BASE_REPO))

    def test_only_same_repository_pr_bypasses_staging_approval(self) -> None:
        self.assertFalse(resolve_context.from_same_repo(pull(3784), BASE_REPO))
        self.assertTrue(
            resolve_context.from_same_repo(
                pull(3732, repository=BASE_REPO),
                BASE_REPO,
            )
        )

    def test_selects_fork_pr_when_base_mirror_shares_sha(self) -> None:
        fork = pull(3784)
        mirror = pull(3787, branch="staging-feature", repository=BASE_REPO)
        client = _GitHub([mirror, fork])

        result = resolve_context.find_pull_request(client, BASE_REPO, self.source())

        self.assertEqual(result, fork)

    def test_rejects_mismatched_source_identity(self) -> None:
        mismatches = {
            "sha": pull(1, sha="b" * 40),
            "branch": pull(1, branch="other"),
            "repository": pull(1, repository="other/sfquickstarts"),
            "base repository": pull(1, base_repository="other/sfquickstarts"),
        }
        for field, candidate in mismatches.items():
            with self.subTest(field=field):
                result = resolve_context.find_pull_request(
                    _GitHub([candidate]), BASE_REPO, self.source()
                )
                self.assertIsNone(result)

    def test_rejects_ambiguous_exact_matches(self) -> None:
        client = _GitHub([pull(1), pull(2)])

        result = resolve_context.find_pull_request(client, BASE_REPO, self.source())

        self.assertIsNone(result)

    def outputs(self, entries: list[gh.Json]) -> dict[str, Any]:
        client = mock.Mock()
        client.paginate.side_effect = [[pull(1)], entries]
        with (
            mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": BASE_REPO}),
            mock.patch.object(resolve_context, "load_event"),
            mock.patch.object(resolve_context, "read_workflow_head", return_value=self.source()),
            mock.patch.object(resolve_context, "read_artifact", return_value=(True, {})),
            mock.patch.object(gh, "GitHub", return_value=client),
            mock.patch.object(gha, "set_output") as plain,
            mock.patch.object(gha, "set_json_output") as encoded,
        ):
            resolve_context.main()
        return dict(call.args for call in plain.mock_calls + encoded.mock_calls)

    def test_removed_only_paths_stay_relevant_but_stage_nothing(self) -> None:
        paths = (
            "site/sfguides/src/old-guide/old-guide.md",
            "journeys/area/old-topic/old-topic.md",
            "journeys/area/sidebar.json",
        )
        for path in paths:
            with self.subTest(path=path):
                outputs = self.outputs([{"filename": path, "status": "removed"}])
                self.assertIs(outputs["has_relevant_changes"], True)
                self.assertEqual(outputs["guide_count"], 0)
                self.assertEqual(outputs["quickstart_names_json"], [])
                self.assertIs(outputs["has_journey_guides"], False)
                self.assertIs(outputs["has_sidebar_changes"], False)

    def test_removed_file_does_not_hide_a_surviving_change(self) -> None:
        folder = "site/sfguides/src/my-guide"
        outputs = self.outputs(
            [
                {"filename": f"{folder}/assets/old.png", "status": "removed"},
                {"filename": f"{folder}/assets/new.png", "status": "added"},
            ]
        )

        self.assertEqual(outputs["quickstart_names_json"], [{"name": "my-guide", "language": "en"}])


if __name__ == "__main__":
    unittest.main()
