"""Regenerate the frozen TNR references of data/tnr/ (make tnr-refs only).

Usage: python refs.py
Writes references.json next to this script: the per-feed metrics of the sample
(metrics.py) and the fingerprint of the report composed from report-drafts.json,
a fictive fixture, with the published template and a frozen clock.
Never run it to make a change pass: a regression is fixed in the code.
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import metrics

HERE = Path(__file__).resolve().parent
TEMPLATE = metrics.BACKEND.parent / "config/report_template.md.example"

from rag import summary_agent  # noqa: E402


def sample_rows(now: datetime) -> list[dict]:
    """Per-feed metrics of every feed of the sample."""

    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    catalog = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    configs = {
        mode: {**catalog[mode], "score_profile": catalog["score_profile"]}
        for mode in ("ia", "cyber")
    }

    return [
        metrics.unit_metrics(
            unit, metrics.read_feed(HERE / unit["file"]), configs[unit["mode"]], now
        )
        for unit in manifest["units"]
    ]


def report(now: datetime) -> dict:
    """Report composed from the fictive drafts, with its fingerprint."""

    state = json.loads((HERE / "report-drafts.json").read_text(encoding="utf-8"))

    # titre, gabarit publié, horloge figée, sans phrase de clôture aléatoire
    with (
        patch.object(summary_agent, "load_report_title", return_value="Synthèse TNR"),
        patch.object(summary_agent, "REPORT_TEMPLATE_PATH", TEMPLATE),
        patch.object(summary_agent, "SENTENCES_PATH", HERE / "absent.yaml"),
        patch.object(summary_agent, "datetime", metrics.frozen(now)),
    ):
        result = summary_agent._compose_node(state)
    fingerprint = hashlib.sha256(
        (result["document"] + result["menu"]).encode()
    ).hexdigest()

    return {
        "sha256": fingerprint,
        "document": result["document"],
        "menu": result["menu"],
    }


def main() -> None:
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    now = datetime.fromisoformat(manifest["captured_at"])
    references = {"units": sample_rows(now), "report": report(now)}
    (HERE / "references.json").write_text(
        json.dumps(references, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )

    # logging
    log_content = (
        f"références : {len(references['units'])} flux, "
        f"rapport {references['report']['sha256'][:12]}"
    )
    print(log_content)


if __name__ == "__main__":
    main()
