"""Contrat des filtres d'ingestion : docs/wiki/components/collection-pipeline.md."""

import unittest
from copy import deepcopy
from unittest.mock import Mock, patch

from feeds.collection import fetch_source
from system.configuration import validate_profile


class FeedFilteringTest(unittest.TestCase):
    def setUp(self):
        self.profile = {
            "name": "Cybersécurité",
            "interests": [],
            "exclude": {"tags": [], "keywords": []},
            "report_guidance": {"preferred_axes": []},
            "filter": {
                "include_tags": [],
                "include_keywords": [],
                "exclude_tags": [],
                "exclude_keywords": [],
            },
        }
        self.category = {"name": "Sécurité"}
        self.source = {
            "name": "Bulletins",
            "url": "https://example.test/feed",
            "priorité": 1,
            "max_items": 1,
        }
        self.response = Mock(content=b"""<rss version="2.0"><channel>
            <title>Security feed</title>
            <item><title>Browser update</title><link>https://example.test/browser</link>
            <description>Desktop vulnerability</description></item>
            <item><title>OpenSSH advisory</title><link>https://example.test/ssh</link>
            <description>Linux authentication vulnerability</description></item>
            <item><title>Account incident</title><link>https://example.test/leak</link>
            <description>Customer data breach disclosed</description></item>
            </channel></rss>""")
        self.response.status_code = 200

    def fetch(self, profile):
        with patch("feeds.collection.requests.get", return_value=self.response):
            result = fetch_source(
                self.category,
                self.source,
                max_age_days=14,
                taxonomy={"linux": ["linux"], "fuites": ["data breach"]},
                profile=profile,
            )
        self.assertIsNone(result["health"]["last_error"])

        return [article["title"] for article in result["articles"]]

    def test_empty_filter_and_legacy_profile_accept_everything(self):
        self.source["max_items"] = 10
        expected = ["Browser update", "OpenSSH advisory", "Account incident"]
        self.assertEqual(expected, self.fetch(self.profile))
        self.assertEqual(expected, self.fetch(None))
        legacy = deepcopy(self.profile)
        del legacy["filter"]
        legacy["exclude"]["keywords"] = ["browser"]
        self.assertEqual(expected, self.fetch(legacy))

    def test_inclusion_is_case_insensitive_and_precedes_item_limit(self):
        self.profile["filter"]["include_keywords"] = ["OPENSSH"]
        self.assertEqual(["OpenSSH advisory"], self.fetch(self.profile))

    def test_keywords_match_the_summary(self):
        self.profile["filter"]["include_keywords"] = ["customer data"]
        self.assertEqual(["Account incident"], self.fetch(self.profile))

    def test_inclusion_combines_tags_and_keywords_as_alternatives(self):
        self.source["max_items"] = 10
        self.profile["filter"]["include_tags"] = ["fuites"]
        self.profile["filter"]["include_keywords"] = ["openssh"]
        self.assertEqual(
            ["OpenSSH advisory", "Account incident"], self.fetch(self.profile)
        )

    def test_exclusions_take_precedence_over_inclusions(self):
        filters = self.profile["filter"]
        filters["include_keywords"] = ["vulnerability"]
        filters["exclude_keywords"] = ["desktop"]
        filters["exclude_tags"] = ["linux"]
        self.assertEqual([], self.fetch(self.profile))

    def test_filter_validation_rejects_malformed_or_misspelled_rules(self):
        self.assertEqual([], validate_profile(self.profile))
        for invalid in (
            None,
            [],
            {"include_keywords": "linux"},
            {"include_tags": [""]},
            {"include_keyword": ["linux"]},
        ):
            with self.subTest(invalid=invalid):
                self.profile["filter"] = invalid
                self.assertTrue(validate_profile(self.profile))


if __name__ == "__main__":
    unittest.main()
