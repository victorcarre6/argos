"""Hermetic APP_ROOT for the tdd tests, built once per process on import.

Tracked configs are copied as they are. Ignored local configs are never read:
each one is seeded from its published .example, so the tests behave the same in
a clean clone and on a configured machine.
"""

import atexit
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP_ROOT = Path(tempfile.mkdtemp(prefix="argos-tdd-"))
atexit.register(shutil.rmtree, APP_ROOT, True)

# configs versionnées ; ponytail: git ls-files, un export sans .git ne lance pas les tests
listing = subprocess.run(
    ["git", "-C", str(REPO), "ls-files", "-z", "config"],
    capture_output=True,
    text=True,
    check=True,
)
tracked = [name for name in listing.stdout.split("\0") if name]

# chaque .example donne aussi la config ignorée qu'il publie
for name in tracked:
    for target in {name, name.removesuffix(".example")}:
        (APP_ROOT / target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / name, APP_ROOT / target)

# unités systemd lues par les réglages du minuteur
(APP_ROOT / "systemd").symlink_to(REPO / "systemd")
os.environ["APP_ROOT"] = str(APP_ROOT)
