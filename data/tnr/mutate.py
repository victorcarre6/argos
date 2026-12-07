"""Measure the full set under each planted regression, on a mutated copy of backend/.

Usage: python mutate.py <corpus directory> <scratch directory> <output prefix>
Writes <output prefix>-m<k>.json.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

# régressions plantées, figées au plan (D2, 06:12)
MUTATIONS = {
    "m1": (
        "feeds/collection.py",
        'rf"(?<!\\w){re.escape(alias.casefold())}(?!\\w)"',
        "re.escape(alias.casefold())",
    ),
    "m2": (
        "feeds/collection.py",
        "{0: 35, 1: 25, 2: 12, 3: 0}",
        "{0: 25, 1: 12, 2: 12, 3: 0}",
    ),
    "m3": (
        "feeds/releases.py",
        'return "patch", "patch_version"',
        'return "minor", "patch_version"',
    ),
    "m4": (
        "feeds/collection.py",
        'if matches["exclude"] or (has_inclusions and not matches["include"]):',
        'if (matches["exclude"] and not matches["include"]) or (\n'
        '                has_inclusions and not matches["include"]\n'
        "            ):",
    ),
}


def mutated_backend(name: str, scratch: Path) -> Path:
    """Copy backend/ and apply exactly one substitution."""

    path, old, new = MUTATIONS[name]
    copy = scratch / f"backend-{name}"
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(
        ROOT / "backend", copy, ignore=shutil.ignore_patterns("__pycache__")
    )
    target = copy / path
    text = target.read_text(encoding="utf-8")
    assert text.count(old) == 1, (name, old)
    target.write_text(text.replace(old, new), encoding="utf-8")

    return copy


def main() -> None:
    corpus, scratch, prefix = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    for name in MUTATIONS:
        env = {**os.environ, "TNR_BACKEND": str(mutated_backend(name, scratch))}
        output = f"{prefix}-{name}.json"
        subprocess.run(
            [sys.executable, str(HERE / "metrics.py"), str(corpus), str(output)],
            env=env,
            check=True,
        )


if __name__ == "__main__":
    main()
