from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeploymentDocumentationTest(unittest.TestCase):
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

    def test_rsync_script_targets_atlas_and_protects_local_state(self) -> None:
        script = (ROOT / "rsync.sh").read_text(encoding="utf-8")

        self.assertIn('readonly REMOTE="user@docker-host"', script)
        self.assertIn('readonly DESTINATION="/home/user/~/argos/"', script)
        self.assertIn("--exclude 'data/'", script)
        self.assertIn("--filter 'protect /.env'", script)
        self.assertIn("--exclude '/.env'", script)
        self.assertIn("--exclude 'config/*.yaml'", script)
        self.assertIn("--exclude 'config/*.yml'", script)
        self.assertIn("--exclude 'config/*.md'", script)
        self.assertIn("--ignore-existing", script)
        self.assertIn("--exclude '*.example'", script)
        self.assertIn('mkdir -p "$DESTINATION" "${DESTINATION}config/"', script)

    def test_atlas_rsync_protects_local_yaml_configuration(self) -> None:
        quick_catch = (ROOT / "docs/QUICK_CATCH.md").read_text(encoding="utf-8")

        self.assertIn("./rsync.sh", quick_catch)
        self.assertIn("/home/user/~/argos", quick_catch)


if __name__ == "__main__":
    unittest.main()
