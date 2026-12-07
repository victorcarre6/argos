"""Filtres et protections du script de déploiement rsync.sh."""

from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RsyncScriptTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("rsync"), "rsync requis")
    def test_rsync_protects_cyber_data_and_configuration(self):
        # exercer les filtres du script réel sur un déploiement temporaire
        script = (ROOT / "rsync.sh").read_text(encoding="utf-8")
        first_pass = script.split("# Amorce", 1)[0]
        filters = re.findall(r"--(filter|exclude) '([^']+)'", first_pass)
        arguments = [
            "rsync",
            "--itemize-changes",
            "--recursive",
            "--delete",
        ]
        for option, value in filters:
            arguments.extend(["--" + option, value])
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            destination = Path(directory) / "destination"
            source.mkdir()
            destination.mkdir()
            protected = (
                "data-cyber/monitoring.db",
                "config/cyber/profile.yaml",
                "config/cyber/report_template.md",
            )
            for relative in protected:
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("configuration distante à conserver")
            (destination / "obsolete.txt").write_text("ancien code")
            arguments.extend([str(source) + "/", str(destination) + "/"])
            result = subprocess.run(
                arguments, capture_output=True, text=True, check=True
            )
            for relative in protected:
                self.assertEqual(
                    "configuration distante à conserver",
                    (destination / relative).read_text(),
                )
            self.assertFalse((destination / "obsolete.txt").exists())
        self.assertIn("obsolete.txt", result.stdout)

    def test_rsync_script_protects_local_state(self) -> None:
        script = (ROOT / "rsync.sh").read_text(encoding="utf-8")

        self.assertIn("--exclude 'data/'", script)
        self.assertIn("--filter 'protect /.env'", script)
        self.assertIn("--exclude '/.env'", script)
        self.assertIn("--exclude 'config/*.yaml'", script)
        self.assertIn("--exclude 'config/*.yml'", script)
        self.assertIn("--exclude 'config/*.md'", script)
        self.assertIn("--ignore-existing", script)
        self.assertIn("--exclude '*.example'", script)
        self.assertIn('mkdir -p "$DESTINATION" "${DESTINATION}config/"', script)

    def test_rsync_reads_its_target_from_a_local_file(self) -> None:
        # ssh et rsync factices en tête du PATH : aucun appel ne quitte la machine
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            stubs = work / "stubs"
            stubs.mkdir()
            called = work / "called"
            for name in ("ssh", "rsync"):
                stub = stubs / name
                stub.write_text(f"#!/bin/sh\necho {name} >> '{called}'\nexit 99\n")
                stub.chmod(0o755)
            script = work / "rsync.sh"
            shutil.copy(ROOT / "rsync.sh", script)
            environment = {"PATH": f"{stubs}:/usr/bin:/bin", "HOME": directory}
            result = subprocess.run(
                ["bash", str(script)],
                capture_output=True,
                text=True,
                timeout=10,
                env=environment,
            )
            self.assertFalse(called.exists(), "ssh ou rsync appelé sans cible locale")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("rsync.local.env", result.stderr)
        example = (ROOT / "rsync.local.env.example").read_text(encoding="utf-8")
        self.assertIn("REMOTE=", example)
        self.assertIn("DESTINATION=", example)

    def test_rsync_keeps_local_files_out_of_the_deployment(self) -> None:
        script = (ROOT / "rsync.sh").read_text(encoding="utf-8")

        self.assertIn("--exclude '*.local.*'", script)
        self.assertIn("--exclude 'lab/'", script)
        self.assertIn("--exclude 'IDEAS.md'", script)


if __name__ == "__main__":
    unittest.main()
