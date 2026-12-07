from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class PriorityUiTest(unittest.TestCase):
    def test_profile_and_report_template_are_available_in_config_yaml(self) -> None:
        config_view = (ROOT / "web/src/views/ConfigView.tsx").read_text(
            encoding="utf-8"
        )

        self.assertIn('name: "profile"', config_view)
        self.assertIn('name: "report_template"', config_view)

    def test_config_and_feed_filters_offer_all_priorities(self) -> None:
        sources_view = (ROOT / "web/src/views/SourcesView.tsx").read_text(
            encoding="utf-8"
        )
        watch_view = (ROOT / "web/src/views/WatchView.tsx").read_text(encoding="utf-8")

        self.assertIn("<option value={0}>P0</option>", sources_view)
        self.assertIn("([0, 1, 2, 3] as Priority[])", sources_view)
        self.assertIn('options={["0", "1", "2", "3"]}', watch_view)

    def test_health_displays_priority_zero_and_one_counts(self) -> None:
        health_view = (ROOT / "web/src/views/HealthView.tsx").read_text(
            encoding="utf-8"
        )

        self.assertIn("appHealth?.signals_p0", health_view)
        self.assertIn("appHealth?.signals_p1", health_view)

    def test_release_reader_displays_importance_and_reason_pills(self) -> None:
        articles = (ROOT / "web/src/components/articles.tsx").read_text(
            encoding="utf-8"
        )
        types = (ROOT / "web/src/types.ts").read_text(encoding="utf-8")

        self.assertIn("Release importance : {article.release_importance}", articles)
        self.assertIn("Raison : {article.release_reason}", articles)
        self.assertIn('release_importance?:', types)
        self.assertIn("release_reason?: string | null", types)


if __name__ == "__main__":
    unittest.main()
