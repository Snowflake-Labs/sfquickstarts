"""Tests for preserving a guide's original AEM publication date."""

from __future__ import annotations

import sys
import unittest
import urllib.parse
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "aem-staging")]

import prepare_aem_payload  # noqa: E402

from publish import publish_quickstart  # noqa: E402


def page_payload() -> str:
    return prepare_aem_payload.build_page_payload(
        "Guide title",
        "/content/dam/snowflake-site/en/content-fragments/quickstarts/guide",
        ["snowflake-site:taxonomy/developer"],
    )


def fields(payload: str) -> list[tuple[str, str]]:
    return urllib.parse.parse_qsl(payload, keep_blank_values=True)


class PublicationDateTest(unittest.TestCase):
    def test_new_page_keeps_generated_publication_date(self) -> None:
        payload = publish_quickstart.page_payload_for_write(page_payload(), page_exists=False)

        values = dict(fields(payload))
        self.assertRegex(
            values[publish_quickstart.PUBLICATION_DATE_FIELD],
            r"^\d{4}-\d{2}-\d{2}T00:00:00\.000Z$",
        )

    def test_existing_page_omits_date_and_preserves_other_fields(self) -> None:
        payload = publish_quickstart.page_payload_for_write(page_payload(), page_exists=True)

        values = fields(payload)
        self.assertNotIn(publish_quickstart.PUBLICATION_DATE_FIELD, dict(values))
        self.assertIn(("./jcr:content/jcr:title", "Guide title"), values)
        self.assertIn(
            ("./jcr:content/cq:tags", "snowflake-site:taxonomy/developer"),
            values,
        )


if __name__ == "__main__":
    unittest.main()
