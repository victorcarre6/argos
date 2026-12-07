"""Défauts publiés : aucun hôte, IP ni partage du déploiement d'origine."""

import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import hermetic  # noqa: E402,F401  APP_ROOT hermétique
from system import settings  # noqa: E402

SHIP_SCRIPT = ROOT / "systemd" / "ship-logs.py"


def load_ship_module():
    """Charge ship-logs.py avec l'environnement courant."""

    spec = importlib.util.spec_from_file_location("ship_logs_defaults", SHIP_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


class PublicDefaultsTest(unittest.TestCase):
    def test_ai_defaults_point_to_a_placeholder_host(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ai.yaml"
            path.write_text("{}\n", encoding="utf-8")
            with patch.object(settings, "AI_CONFIG_PATH", path):
                config = settings.load_ai_config()
        self.assertEqual("http://ollama.example.lan:11434", config["embedding"]["url"])
        self.assertEqual("http://ollama.example.lan:11434", config["assistant"]["url"])

    def test_log_share_comes_from_the_environment(self) -> None:
        with patch.dict(os.environ, {"ARGOS_LOG_SHARE": "/tmp/share"}):
            module = load_ship_module()
        self.assertEqual(Path("/tmp/share"), module.LOG_ROOT)

    def test_log_share_default_is_generic(self) -> None:
        with patch.dict(os.environ):
            os.environ.pop("ARGOS_LOG_SHARE", None)
            module = load_ship_module()
        self.assertEqual(Path("/srv/logs"), module.LOG_ROOT)


if __name__ == "__main__":
    unittest.main()
