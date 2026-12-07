"""Réplique les journaux locaux Argos vers le NAS hors du processus Flask."""

from argparse import ArgumentParser
from contextlib import suppress
import fcntl
import json
import os
from pathlib import Path
import socket
import sys
from tempfile import NamedTemporaryFile

LOG_ROOT = Path(os.environ.get("ARGOS_LOG_SHARE", "/srv/logs"))
STREAMS = ("api", "collect", "telegram")
MODES = {"ia": "data", "cyber": "data-cyber"}
BACKUPS = 3
MAX_SIZE = 5 * 1024 * 1024
COPY_SIZE = 256 * 1024
NETWORK_FS = {"nfs", "nfs4", "cifs", "smb3"}


def network_mount(destination):
    """Vérifie le montage couvrant le chemin, y compris un éventuel surmontage."""
    matches = []
    for line in Path("/proc/mounts").read_text().splitlines():
        _, target, filesystem, *_ = line.split()
        mount = Path(target.replace(r"\040", " "))
        if destination == mount or mount in destination.parents:
            matches.append((mount, filesystem))
    if not matches:
        return False
    _, filesystem = max(reversed(matches), key=lambda match: len(match[0].parts))

    return filesystem in NETWORK_FS


def save_state(path, state):
    """Publie le checkpoint après la confirmation d'écriture du lot."""
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(state, stream)
            stream.flush()
            os.fsync(stream.fileno())
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def append(destination, block):
    """Ajoute des lignes complètes et conserve des copies NAS tournantes."""
    with suppress(FileNotFoundError):
        if destination.stat().st_size + len(block) > MAX_SIZE:
            for index in range(BACKUPS, 1, -1):
                source = destination.with_suffix(f".log.{index - 1}")
                with suppress(FileNotFoundError):
                    source.replace(destination.with_suffix(f".log.{index}"))
            destination.replace(destination.with_suffix(".log.1"))
    with destination.open("ab") as stream:
        stream.write(block)
        stream.flush()
        os.fsync(stream.fileno())


def sync_stream(source, destination, offsets, checkpoint):
    """Rattrape les générations locales conservées, de la plus ancienne à l'active."""
    archive_paths = [
        source.with_suffix(f".log.{index}") for index in range(BACKUPS, 0, -1)
    ]
    seen = {}
    for path in [*archive_paths, source]:
        try:
            stream = path.open("rb")
        except FileNotFoundError:
            continue
        with stream:
            info = os.fstat(stream.fileno())
            key = f"{info.st_dev}:{info.st_ino}"
            offset = offsets.get(key, 0)
            if offset > info.st_size:
                offset = 0
            stream.seek(offset)
            while stream.tell() < info.st_size:
                block = stream.read(COPY_SIZE)
                last_newline = block.rfind(b"\n")
                if last_newline < 0:
                    # une exception sur plusieurs lignes peut dépasser la taille d'un lot
                    block += stream.readline()
                    if not block.endswith(b"\n"):
                        break
                else:
                    block = block[: last_newline + 1]
                append(destination, block)
                offset += len(block)
                stream.seek(offset)
                offsets[key] = offset
                checkpoint()
            seen[key] = offset
    # Un fichier peut être renommé pendant la liste. Conserve le checkpoint
    # des derniers inodes même s'ils n'ont pas été vus lors de cette passe.
    recent = {**offsets, **seen}
    offsets.clear()
    offsets.update(list(recent.items())[-2 * (BACKUPS + 1) :])


def ship(project, destination, state_path, host, *, local_test=False):
    """Copie les flux locaux indépendamment pour chaque instance Argos."""
    if local_test and (destination == LOG_ROOT or LOG_ROOT in destination.parents):
        raise ValueError(
            "--local-test requiert une destination hors du partage de production"
        )
    if not local_test and not network_mount(destination):
        raise OSError(f"partage NAS non monté : {destination}")
    if not host or host in {".", ".."} or "/" in host:
        raise ValueError("nom d'hôte invalide")
    if not destination.is_dir():
        raise FileNotFoundError(destination)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    with state_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(state_path.read_text()) if state_path.exists() else {}

        def checkpoint():
            save_state(state_path, state)

        output = destination / "argos" / host
        output.mkdir(parents=True, exist_ok=True)
        for mode, directory in MODES.items():
            for name in STREAMS:
                source = project / directory / "logs" / f"{name}.log"
                target = output / f"{mode}-{name}.log"
                offsets = state.setdefault(target.name, {})
                sync_stream(source, target, offsets, checkpoint)
        checkpoint()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--destination", type=Path, default=LOG_ROOT)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--host", default=socket.gethostname())
    parser.add_argument("--local-test", action="store_true")
    args = parser.parse_args()
    if args.local_test and args.state is None:
        parser.error("--local-test requiert un checkpoint de test avec --state")
    state = args.state or args.project / "data" / ".log-shipper.json"
    try:
        ship(
            args.project,
            args.destination.resolve(),
            state,
            args.host,
            local_test=args.local_test,
        )
    except (OSError, ValueError) as error:
        print(f"Copie NAS Argos : {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
