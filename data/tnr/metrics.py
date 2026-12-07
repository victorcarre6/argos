"""Measure the TNR quality metrics of captured feeds, one unit (feed) at a time.

Usage: python metrics.py <corpus directory> <output json>
The corpus holds manifest.json, catalog.json (frozen taxonomy) and the feeds.
TNR_BACKEND=<copy of backend/> measures a mutated copy instead of backend/.
Each feed goes through feeds.collection.fetch_source with requests mocked by the
captured bytes and the clock frozen at the capture instant.
"""

import gzip
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
# TNR_BACKEND : copie mutée du backend, pour les régressions plantées
BACKEND = Path(os.environ.get("TNR_BACKEND", ROOT / "backend")).resolve()
sys.path.insert(0, str(BACKEND))

from feeds import collection  # noqa: E402

assert Path(collection.__file__).resolve().is_relative_to(BACKEND), collection.__file__


# profil fictif figé le 06:12 : mesure du taux d'acceptation du filtre d'ingestion
FILTER_PROFILES = {
    "ia": {
        "filter": {
            "include_tags": ["releases", "securite", "modeles"],
            "include_keywords": ["model", "security"],
            "exclude_tags": [],
            "exclude_keywords": ["beta", "preview", "webinar"],
        }
    },
    "cyber": {
        "filter": {
            "include_tags": ["vulnerabilites", "fuites_de_donnees"],
            "include_keywords": ["linux", "openssh"],
            "exclude_tags": [],
            "exclude_keywords": ["windows"],
        }
    },
}
RELEASE_CLASSES = ("important", "major", "minor", "patch", "prerelease", "unknown", "")


def frozen(moment: datetime) -> type:
    """Return a datetime subclass whose now() is fixed at moment."""

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz)

    return FrozenDatetime


def ingest(
    unit: dict, content: bytes, config: dict, profile: dict, now: datetime
) -> list:
    """Articles fetch_source keeps for one captured feed."""

    response = Mock(status_code=200, content=content)
    response.raise_for_status = Mock()
    with (
        patch.object(collection.requests, "get", return_value=response),
        patch.object(collection, "datetime", frozen(now)),
        patch.object(collection, "utcnow", return_value=now.isoformat()),
    ):
        result = collection.fetch_source(
            {"name": unit["category"]},
            unit["source"],
            max_age_days=int(config.get("collection", {}).get("max_age_days", 14)),
            taxonomy=config.get("tags", {}),
            profile=profile,
        )

    return result["articles"]


def unit_metrics(unit: dict, content: bytes, config: dict, now: datetime) -> dict:
    """Raw counts and sums of one feed, so that any estimator can be rebuilt."""

    articles = ingest(unit, content, config, config["score_profile"], now)
    accepted = ingest(unit, content, config, FILTER_PROFILES[unit["mode"]], now)

    # empreinte des sorties item par item
    outputs = [
        [a["id"], a["score"], sorted(a["tags"]), a["release_importance"]]
        for a in articles
    ]
    fingerprint = hashlib.sha256(json.dumps(outputs).encode()).hexdigest()

    # cellule chemin : items récents portant un mot-clé d'exclusion du profil figé
    excluded = FILTER_PROFILES[unit["mode"]]["filter"]["exclude_keywords"]
    exclude_hits = sum(
        1
        for a in articles
        if any(
            keyword in f"{a['title']} {a['summary']}".casefold() for keyword in excluded
        )
    )

    release_counts = {name: 0 for name in RELEASE_CLASSES}
    for article in articles:
        release_counts[article["release_importance"] or ""] += 1

    return {
        "unit": unit["unit"],
        "stratum": unit["stratum"],
        "items": len(articles),
        "tagged": sum(1 for a in articles if a["tags"]),
        "tags": sum(len(a["tags"]) for a in articles),
        "score_sum": sum(a["score"] for a in articles),
        "release": release_counts,
        "accepted": len(accepted),
        "exclude_hits": exclude_hits,
        "fingerprint": fingerprint,
    }


def read_feed(path: Path) -> bytes:
    """Raw bytes of a captured feed, gzip-compressed or not."""

    content = path.read_bytes()

    return gzip.decompress(content) if path.suffix == ".gz" else content


def main() -> None:
    corpus = Path(sys.argv[1])
    manifest = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    now = datetime.fromisoformat(manifest["captured_at"])
    # taxonomie, âge maximal et profil de score figés avec le corpus, pas lus dans config/
    catalog = json.loads((corpus / "catalog.json").read_text(encoding="utf-8"))
    configs = {
        mode: {**catalog[mode], "score_profile": catalog["score_profile"]}
        for mode in ("ia", "cyber")
    }

    # une ligne par flux capturé
    captured = [unit for unit in manifest["units"] if "file" in unit]
    rows = [
        unit_metrics(unit, read_feed(corpus / unit["file"]), configs[unit["mode"]], now)
        for unit in captured
    ]

    Path(sys.argv[2]).write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    log_content = f"{len(rows)} flux mesurés, {sum(r['items'] for r in rows)} items"
    print(log_content)


if __name__ == "__main__":
    main()
