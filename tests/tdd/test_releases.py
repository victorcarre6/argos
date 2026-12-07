import unittest

from feeds.releases import classify_release, release_classification


class ReleaseClassificationTest(unittest.TestCase):
    def test_stable_semver_levels_are_classified(self) -> None:
        self.assertEqual(
            ("major", "stable_major_version"), classify_release("Framework v3.0.0", "")
        )
        self.assertEqual(
            ("minor", "minor_version"), classify_release("Framework 3.2.0", "")
        )
        self.assertEqual(
            ("patch", "patch_version"), classify_release("Framework 3.2.1", "")
        )
        self.assertEqual(
            ("minor", "minor_version"), classify_release("Framework 0.10.0", "")
        )
        self.assertEqual(
            ("major", "stable_major_version"), classify_release("Framework v4", "")
        )

    def test_prerelease_takes_precedence_over_future_major(self) -> None:
        self.assertEqual(
            ("prerelease", "prerelease_marker"),
            classify_release("Framework v4.0.0-rc1", "Release candidate"),
        )

    def test_critical_security_and_structural_changes_are_important(self) -> None:
        self.assertEqual(
            ("important", "critical_security_fix"),
            classify_release("Framework 2.4.1", "Fixes a critical RCE vulnerability"),
        )
        self.assertEqual(
            ("important", "structural_change"),
            classify_release("Framework 2.4.0", "Includes breaking changes"),
        )

    def test_calver_and_unrecognized_versions_stay_unknown(self) -> None:
        self.assertEqual(
            ("unknown", "no_recognized_version"),
            classify_release("August 2026 release", "Improvements"),
        )
        self.assertEqual(
            ("unknown", "calendar_version"),
            classify_release("Framework 25.10", "Improvements"),
        )

    def test_non_release_articles_have_no_classification(self) -> None:
        self.assertEqual(
            (None, None),
            release_classification("Framework 3.0.0", "", ["agents"]),
        )


if __name__ == "__main__":
    unittest.main()
