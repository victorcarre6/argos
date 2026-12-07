"""Le rapport d'exemple publié est fictif et suit le format des rapports générés."""

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from system import reports  # noqa: E402

EXAMPLES = ROOT / "examples"


class ExampleReportTest(unittest.TestCase):
    def setUp(self) -> None:
        found = sorted(EXAMPLES.glob("report_*.md"))
        self.assertEqual(1, len(found), "un seul rapport d'exemple attendu")
        self.path = found[0]
        self.text = self.path.read_text(encoding="utf-8")

    def test_name_follows_the_generated_report_pattern(self) -> None:
        self.assertRegex(self.path.name, reports.REPORT_NAME)
        reports.report_generated_at(self.path)

    def test_document_follows_the_published_template(self) -> None:
        lines = self.text.splitlines()

        self.assertRegex(lines[0], r"^# .+ — \d{2}/\d{2}/\d{4} \d{2}:\d{2} \S+$")
        self.assertRegex(
            lines[2], r"^> Générée le \S+ à partir de \d+ nouveaux signaux P0/P1\.$"
        )
        numbers = [int(n) for n in re.findall(r"(?m)^## (\d+)\. ", self.text)]
        self.assertEqual(list(range(1, len(numbers) + 1)), numbers)

    def test_every_citation_has_a_fictive_source(self) -> None:
        cited = set(re.findall(r"\[(\d+) – P[0-3]\](?! \[)", self.text))
        listed = set(re.findall(r"(?m)^\[(\d+) – P[0-3]\] \[", self.text))
        hosts = set(re.findall(r"https?://([^/)\s]+)", self.text))

        self.assertTrue(cited)
        self.assertEqual(cited, listed)
        self.assertLessEqual(hosts, {"example.org", "example.com"})


if __name__ == "__main__":
    unittest.main()
