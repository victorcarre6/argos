"""Capture once the public RSS/Atom feeds of both catalogues for the TNR full set.

Usage: python capture.py <output directory>
Writes <mode>/<NNN>.xml (raw bytes), catalog.json (taxonomy) and manifest.json.
Feeds that fail are kept in the manifest with their error and excluded from the
population.
"""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from feeds.collection import _source_tags  # noqa: E402

CATALOGUES = {
    "ia": ROOT / "config/sources.yml",
    "cyber": ROOT / "config/cyber/sources.yml",
}
HEADERS = {
    "User-Agent": "Argos/2.0 (+local RSS reader)",
    "Accept": "application/rss+xml, application/atom+xml, text/xml",
}


def catalogue_units() -> list[dict]:
    """One unit per enabled source of both catalogues, with its stratum."""

    units = []
    for mode, path in CATALOGUES.items():
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        for category in config["categories"]:
            for source in category["sources"]:
                if source.get("enabled", True) is False:
                    continue
                kind = "release" if "releases" in _source_tags(source) else "article"
                units.append(
                    {
                        "unit": f"{mode}-{len(units):03d}",
                        "mode": mode,
                        "category": category["name"],
                        "type": kind,
                        "stratum": f"{mode}|{category['name']}|{kind}",
                        "source": source,
                    }
                )

    return units


def fetch(unit: dict, output: Path) -> dict:
    """Download one feed and record its status in the unit."""

    try:
        response = requests.get(unit["source"]["url"], timeout=20, headers=HEADERS)
        unit["http_status"] = response.status_code
        response.raise_for_status()
    except requests.RequestException as exc:
        unit["error"] = str(exc)[:300]
        return unit

    # octets bruts : fetch_source les relit tels quels
    path = output / unit["mode"] / f"{unit['unit']}.xml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    unit["file"] = str(path.relative_to(output))
    unit["bytes"] = len(response.content)
    unit["sha256"] = hashlib.sha256(response.content).hexdigest()

    return unit


def main() -> None:
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    captured_at = datetime.now(timezone.utc).isoformat()

    # une requête par flux, comme la collecte
    units = catalogue_units()
    with ThreadPoolExecutor(max_workers=8) as pool:
        units = list(pool.map(lambda unit: fetch(unit, output), units))

    # taxonomie et âge maximal figés avec la capture
    catalog = {}
    for mode, path in CATALOGUES.items():
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        catalog[mode] = {
            "tags": config["tags"],
            "collection": config.get("collection", {}),
        }
    profile = ROOT / "config/profile.yaml.example"
    catalog["score_profile"] = yaml.safe_load(profile.read_text(encoding="utf-8"))
    (output / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    manifest = {"captured_at": captured_at, "units": units}
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    failed = [unit["unit"] for unit in units if "file" not in unit]
    log_content = (
        f"{len(units)} flux, {len(units) - len(failed)} capturés, échecs : {failed}"
    )
    print(log_content)


if __name__ == "__main__":
    main()
