import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from system import logs as logs_module  # noqa: E402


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
    def test_compose_mounts_the_project_directory_at_depth_two(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

        self.assertIn("LOG_DIR: /var/log/app", compose)
        self.assertIn('PYTHONUNBUFFERED: "1"', compose)
        self.assertIn("${NAS_LOGS:-/srv/share/logs}/argos:/var/log/app", compose)


if __name__ == "__main__":
    unittest.main()
