"""Regression checks for the staging status reported to GitHub."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "deploy")]

import report_status  # noqa: E402


class StagingStatusTest(unittest.TestCase):
    def test_bulk_skip_only_applies_to_guides(self) -> None:
        for sidebar, expected in (
            ("failure", "failure"),
            ("cancelled", "failure"),
            ("success", "success"),
            ("skipped", "success"),
        ):
            env = {
                "VALIDATIONS_PASSED": "true",
                "STAGE_GUIDES": "false",
                "GUIDE_COUNT": "4",
                "STAGE_RESULTS": f"skipped {sidebar} skipped",
            }
            with self.subTest(sidebar=sidebar), patch.dict(os.environ, env, clear=True):
                self.assertEqual(report_status.verdict()[0], expected)
