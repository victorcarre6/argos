import importlib.util
import logging
import os
import subprocess
import time
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from system import logs as logs_module  # noqa: E402


SHIP_SCRIPT = ROOT / "systemd" / "ship-logs.py"
SPEC = importlib.util.spec_from_file_location("ship_logs", SHIP_SCRIPT)
SHIP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SHIP)
KIOSK = ROOT.parent / "kiosk" / "central-logs.sh"


class LogStreamTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self._reset_loggers)
        self._reset_loggers()

    @staticmethod
    def _reset_loggers() -> None:
        for stream in logs_module.STREAMS:
            logger = logging.getLogger(stream)
            for handler in list(logger.handlers):
                handler.close()
                logger.removeHandler(handler)
            logger.propagate = True

    def _configure(self, directory: Path | None = None) -> Path:
        target = directory or Path(self.directory.name)
        with patch.object(logs_module, "LOG_DIR", target):
            logs_module.configure_logging()
        return target

    def test_streams_exist_before_any_line_is_written(self) -> None:
        target = self._configure()

        self.assertEqual(
            sorted(path.name for path in target.iterdir()),
            ["api.log", "collect.log", "telegram.log"],
        )

    def test_line_is_flushed_with_an_iso_timestamp_prefix(self) -> None:
        target = self._configure()

        logging.getLogger("collect").info("Collecte manual démarrée : 3 sources")

        lines = (target / "collect.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertRegex(
            lines[0],
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4} \[INFO\] "
            r"Collecte manual démarrée : 3 sources$",
        )

    def test_streams_do_not_propagate_to_the_root_logger(self) -> None:
        self._configure()

        for stream in logs_module.STREAMS:
            self.assertFalse(logging.getLogger(stream).propagate)

    def test_configuration_is_idempotent(self) -> None:
        target = self._configure()
        self._configure(target)

        self.assertEqual(len(logging.getLogger("api").handlers), 1)

    def test_unreachable_directory_falls_back_to_stderr(self) -> None:
        unreachable = Path(self.directory.name) / "fichier"
        unreachable.write_text("", encoding="utf-8")

        self._configure(unreachable / "logs")

        self.assertEqual(logging.getLogger("api").handlers, [])


class KioskContractTest(unittest.TestCase):
    def test_compose_uses_local_log_dirs_for_both_modes(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

        self.assertIn("LOG_DIR: /var/log/app", compose)
        self.assertIn('PYTHONUNBUFFERED: "1"', compose)
        self.assertIn("./data/logs:/var/log/app", compose)
        self.assertIn("./data-cyber/logs:/var/log/app", compose)
        self.assertNotIn("NAS_LOGS", compose)


class ShipperTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name)
        self.destination = self.project / "share"
        self.state = self.project / "state.json"
        self.source = self.project / "data" / "logs" / "api.log"
        self.source.parent.mkdir(parents=True)
        self.target = self.destination / "argos" / "host-test" / "ia-api.log"

    def ship(self, **kwargs):
        SHIP.ship(self.project, self.destination, self.state, "host-test", **kwargs)

    def test_keeps_logging_during_outage_and_resumes_after_local_rotation(self):
        with open(self.source, "w") as local:
            local.write("before\n")
        with self.assertRaises(FileNotFoundError):
            self.ship(local_test=True)
        self.assertFalse(self.state.exists())

        self.destination.mkdir()
        self.ship(local_test=True)
        self.assertEqual(self.target.read_text(), "before\n")

        with self.source.open("a") as local:
            local.write("during outage\n")
        with patch.object(SHIP, "append", side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                self.ship(local_test=True)
        self.source.rename(self.source.with_suffix(".log.1"))
        self.source.write_text("after rotation\n")

        self.ship(local_test=True)
        self.ship(local_test=True)
        self.assertEqual(
            self.target.read_text(), "before\nduring outage\nafter rotation\n"
        )

    def test_does_not_write_below_an_unmounted_share(self):
        self.destination.mkdir()
        self.source.write_text("local stays\n")

        with self.assertRaisesRegex(OSError, "non monté"):
            self.ship()

        self.assertEqual(list(self.destination.iterdir()), [])
        self.assertFalse(self.state.exists())

    def test_copies_complete_lines_and_bounds_the_nas_files(self):
        self.destination.mkdir()
        self.source.write_text("one\npar")
        with patch.object(SHIP, "MAX_SIZE", 8):
            self.ship(local_test=True)
            self.assertEqual(self.target.read_text(), "one\n")
            with self.source.open("a") as local:
                local.write("tial\n")
            self.ship(local_test=True)
            self.ship(local_test=True)
        self.assertEqual(self.target.read_text(), "partial\n")
        self.assertEqual(self.target.with_suffix(".log.1").read_text(), "one\n")

    @unittest.skipUnless(KIOSK.is_file(), "dépôt Kiosk absent")
    def test_synthetic_argos_event_reaches_an_already_open_kiosk_view(self):
        self.destination.mkdir()
        screen = self.project / "screen.txt"
        env = {
            **os.environ,
            # chemin absent : le .env local de kiosk n'écrase pas KIOSK_LOG_ROOT
            "KIOSK_ENV_FILE": str(self.project / "absent.env"),
            "KIOSK_LOG_ROOT": str(self.destination),
            "KIOSK_LOG_POLL_SECONDS": "0.05",
        }
        with screen.open("wb") as display:
            proc = subprocess.Popen(["bash", str(KIOSK)], env=env, stdout=display)
            try:
                self.wait_for(screen, "Aucun journal actif")
                for directory, message in (
                    (self.source.parent, "argos-kiosk-synthetic"),
                    (
                        self.project / "data-cyber" / "logs",
                        "argos-cyber-kiosk-synthetic",
                    ),
                ):
                    LogStreamTest._reset_loggers()
                    with patch.object(logs_module, "LOG_DIR", directory):
                        logs_module.configure_logging()
                    logging.getLogger("api").info(message)
                LogStreamTest._reset_loggers()
                command = [
                    sys.executable,
                    str(SHIP_SCRIPT),
                    "--project",
                    str(self.project),
                    "--destination",
                    str(self.destination),
                    "--host",
                    "host-test",
                    "--state",
                    str(self.state),
                    "--local-test",
                ]
                subprocess.run(command, check=True)
                self.wait_for(screen, "[INFO] argos-kiosk-synthetic")
                self.wait_for(screen, "[INFO] argos-cyber-kiosk-synthetic")
                captured = screen.read_text()
                self.assertRegex(
                    captured,
                    r"\[argos/host-test/ia-api.log\] .+ argos-kiosk-synthetic",
                )
                self.assertRegex(
                    captured,
                    r"\[argos/host-test/cyber-api.log\] .+ argos-cyber-kiosk-synthetic",
                )
            finally:
                proc.terminate()
                proc.wait(timeout=4)

    def wait_for(self, screen, message):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if message in screen.read_text():
                return
            time.sleep(0.03)
        self.fail(f"{message!r} absent du rendu : {screen.read_text()!r}")


if __name__ == "__main__":
    unittest.main()
