"""Tests that the staging artifact covers the guides the deploy side will stage."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "validate")]

import collect_pr_changes  # noqa: E402
import stage_payloads  # noqa: E402

FOLDER = "site/sfguides/src/my-guide"


def recorded(changes: collect_pr_changes.Changes) -> dict[str, Any]:
    """Return what the staging step would read from pr-changes.json."""
    with mock.patch.object(collect_pr_changes, "CHANGES_FILE") as target:
        collect_pr_changes.write_changes(changes, {})
    data: dict[str, Any] = json.loads(target.write_text.call_args.args[0])
    return data


class StagePayloadsTest(unittest.TestCase):
    def test_image_only_change_selects_guide_for_payload(self) -> None:
        changes = collect_pr_changes.classify(
            [{"filename": f"{FOLDER}/assets/a.png", "status": "modified", "sha": "b" * 40}]
        )
        changes.downloaded_files = [f"{FOLDER}/assets/a.png", f"{FOLDER}/my-guide.md"]
        self.assertEqual(stage_payloads.quickstart_names(recorded(changes)), ["my-guide"])

    def test_removed_only_paths_stay_relevant_but_stage_nothing(self) -> None:
        paths = (
            f"{FOLDER}/my-guide.md",
            "journeys/area/old-topic/old-topic.md",
            "journeys/area/sidebar.json",
        )
        for path in paths:
            with self.subTest(path=path):
                changes = recorded(
                    collect_pr_changes.classify([{"filename": path, "status": "removed"}])
                )
                self.assertIs(changes["has_relevant_changes"], True)
                self.assertEqual(stage_payloads.quickstart_names(changes), [])
                self.assertEqual(changes["journey_guides"], [])
                self.assertEqual(changes["sidebar_files"], [])


if __name__ == "__main__":
    unittest.main()
