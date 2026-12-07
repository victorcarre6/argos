"""D4 statistical validation of the TNR sample against the frozen plan.

Usage: python validate.py <full-metrics prefix> <sample-metrics prefix> <sample manifest>
Reads <prefix>.json and <prefix>-m1..m4.json for the full set and the sample,
prints each criterion and exits 1 if one fails.
"""

import json
import sys
from pathlib import Path

from draw import cell, draw, estimate

B = 2000
SIM_SEED = 7_000_000
CRITERIA = (
    "items_per_feed",
    "tags_per_item",
    "score_mean",
    "acceptance",
    "release_patch",
    "release_minor",
)
TARGETS = {
    "m1": ("tags_per_item",),
    "m2": ("score_mean",),
    "m3": ("release_patch", "release_minor"),
    "m4": ("acceptance",),
}


def load(prefix: str, suffix: str = "") -> list[dict]:
    return json.loads(Path(f"{prefix}{suffix}.json").read_text(encoding="utf-8"))


def with_sample(full: list[dict], sample: list[dict]) -> list[dict]:
    """Full rows where the drawn units are replaced by their sample measurement."""

    measured = {row["unit"]: row for row in sample}

    return [measured.get(row["unit"], row) for row in full]


def main() -> None:
    full, sample = load(sys.argv[1]), load(sys.argv[2])
    manifest = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    drawn = [unit["unit"] for unit in manifest["units"]]
    rows = with_sample(full, sample)
    failures = []

    # couverture : chaque strate et chaque cellule chemin de la population
    population = {cell(row) for row in full} | {row["stratum"] for row in full}
    present = {cell(row) for row in rows if row["unit"] in drawn}
    present |= {row["stratum"] for row in rows if row["unit"] in drawn}
    missing = sorted(population - present)
    log_content = (
        f"couverture : {len(present)}/{len(population)} cellules, manquantes {missing}"
    )
    print(log_content)
    if missing:
        failures.append("couverture")

    # intervalle à 95 % de l'estimateur du plan
    simulated = [estimate(full, draw(full, SIM_SEED + b)) for b in range(B)]
    value = estimate(rows, drawn)
    for name in CRITERIA:
        ordered = sorted(sim[name] for sim in simulated)
        low, high = ordered[int(0.025 * B)], ordered[int(0.975 * B) - 1]
        inside = low <= value[name] <= high
        log_content = f"IC95 {name} : {value[name]:.4f} dans [{low:.4f}, {high:.4f}] {'OK' if inside else 'ÉCHEC'}"
        print(log_content)
        if not inside:
            failures.append(f"IC95 {name}")

    # sensibilité : même sens sur le jeu complet et sur l'échantillon
    every = [row["unit"] for row in full]
    truth = estimate(full, every)
    for mutation, names in TARGETS.items():
        mutated_full = load(sys.argv[1], f"-{mutation}")
        mutated_rows = with_sample(mutated_full, load(sys.argv[2], f"-{mutation}"))
        full_delta = estimate(mutated_full, every)
        sample_delta = estimate(mutated_rows, drawn)
        for name in names:
            on_full = full_delta[name] - truth[name]
            on_sample = sample_delta[name] - value[name]
            same = on_full != 0 and on_sample * on_full > 0
            log_content = f"sensibilité {mutation} {name} : complet {on_full:+.4f}, échantillon {on_sample:+.4f} {'OK' if same else 'ÉCHEC'}"
            print(log_content)
            if not same:
                failures.append(f"sensibilité {mutation}")

    print("D4 :", "VERT" if not failures else f"ROUGE {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
