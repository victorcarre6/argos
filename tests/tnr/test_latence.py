"""Ingestion latency against the machine-local reference, on demand only.

Runs with TNR_LATENCE=1. The reference comes from the alternated control
(python data/tnr/latency.py alternate <departure backend>) on this machine.
An overshoot counts only when a second series confirms it; if this test and
the alternated control disagree, the alternated control decides.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

TNR = Path(__file__).resolve().parents[2] / "data/tnr"
REFERENCE = TNR / "latence.local.json"


def measure() -> float:
    """One latency measurement of the current tree in a fresh process."""

    command = [sys.executable, str(TNR / "latency.py")]
    output = subprocess.run(command, capture_output=True, text=True, check=True)

    return float(output.stdout)


@unittest.skipUnless(os.environ.get("TNR_LATENCE"), "latence à la demande")
class LatencyTest(unittest.TestCase):
    def test_ingestion_stays_within_tolerance(self) -> None:
        if not REFERENCE.is_file():
            self.skipTest(f"référence absente : {REFERENCE.name}, voir latency.py")
        reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
        limit = reference["current_median"] * (1 + reference["tolerance"])

        # second série seulement si la première dépasse
        first = measure()
        if first <= limit:
            return
        second = measure()
        self.assertLessEqual(second, limit, f"deux séries au-dessus : {first:.3f} s")


if __name__ == "__main__":
    unittest.main()
