from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeploymentDocumentationTest(unittest.TestCase):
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
