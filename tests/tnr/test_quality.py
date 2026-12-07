"""Quality non-regression: the data/tnr/ sample against its frozen references.

A failure is a regression to fix in the code. The references change only
through make tnr-refs, never to make a change pass.
"""

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

TNR = Path(__file__).resolve().parents[2] / "data/tnr"
sys.path.insert(0, str(TNR))

import refs  # noqa: E402


class QualityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        manifest = json.loads((TNR / "manifest.json").read_text(encoding="utf-8"))
        cls.now = datetime.fromisoformat(manifest["captured_at"])
        references = (TNR / "references.json").read_text(encoding="utf-8")
        cls.references = json.loads(references)

    def test_each_feed_keeps_its_metrics(self) -> None:
        frozen = {row["unit"]: row for row in self.references["units"]}
        rows = refs.sample_rows(self.now)

        # même échantillon, puis mêmes métriques flux par flux
        self.assertEqual(sorted(frozen), sorted(row["unit"] for row in rows))
        for row in rows:
            with self.subTest(unit=row["unit"]):
                self.assertEqual(frozen[row["unit"]], row)

    def test_report_keeps_its_rendering(self) -> None:
        frozen = self.references["report"]
        report = refs.report(self.now)

        self.assertEqual(frozen["document"], report["document"])
        self.assertEqual(frozen["menu"], report["menu"])
        self.assertEqual(frozen["sha256"], report["sha256"])


if __name__ == "__main__":
    unittest.main()
