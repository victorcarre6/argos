import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import yaml

import system.configuration as configuration
import system.settings as settings
from app import app
from feeds.database import connect, initialize


class ConfigurationTest(unittest.TestCase):
    def test_profile_and_report_template_examples_are_valid(self) -> None:
        root = Path(__file__).resolve().parents[1]
        profile = yaml.safe_load(
            (root / "config/profile.yaml.example").read_text(encoding="utf-8")
        )
        template = (root / "config/report_template.md.example").read_text(
            encoding="utf-8"
        )

        self.assertEqual([], configuration.validate_profile(profile))
        self.assertEqual([], configuration.validate_report_template(template))

    def setUp(self) -> None:
        initialize()
        self.client = app.test_client()

    def test_yaml_configuration_is_read_and_validated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ai.yaml"
            path.write_text("assistant:\n  model: test\n", encoding="utf-8")
            with patch.dict(configuration.CONFIG_FILES, {"ai": path}):
                response = self.client.get("/api/config/ai")
                self.assertEqual(200, response.status_code)
                self.assertIn("model: test", response.get_json()["content"])

                invalid = self.client.put(
                    "/api/config/ai", json={"content": "assistant: ["}
                )
                self.assertEqual(400, invalid.status_code)
                self.assertEqual(
                    "assistant:\n  model: test\n", path.read_text(encoding="utf-8")
                )

    def test_priority_zero_is_valid_for_sources(self) -> None:
        config = deepcopy(settings.load_sources_config())
        config["categories"][0]["sources"][0]["priorité"] = 0

        errors = configuration.validate(config)

        self.assertFalse(any("priorité" in error for error in errors), errors)

    def test_profile_configuration_is_validated_before_save(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.yaml"
            path.write_text("name: Existant\n", encoding="utf-8")
            valid = (
                "name: Test\ninterests: []\nexclude:\n  tags: []\n  keywords: []\n"
                "report_guidance:\n  preferred_axes: []\n"
            )
            with patch.dict(configuration.CONFIG_FILES, {"profile": path}):
                refused = self.client.put(
                    "/api/config/profile", json={"content": "name: Test\n"}
                )
                saved = self.client.put("/api/config/profile", json={"content": valid})
        self.assertEqual(400, refused.status_code)
        self.assertEqual(200, saved.status_code)

    def test_report_template_requires_every_supported_variable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report_template.md"
            path.write_text("ancien", encoding="utf-8")
            valid = (
                "# {report_title} — {generated_at}\n\n{generated_at_iso} "
                "{signal_count}\n\n{sections}\n"
            )
            with patch.dict(configuration.CONFIG_FILES, {"report_template": path}):
                refused = self.client.put(
                    "/api/config/report_template", json={"content": "# Rapport"}
                )
                saved = self.client.put(
                    "/api/config/report_template", json={"content": valid}
                )
        self.assertEqual(400, refused.status_code)
        self.assertEqual(200, saved.status_code)

    def test_partial_ai_sections_receive_missing_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ai.yaml"
            path.write_text("assistant:\n  model: custom\n", encoding="utf-8")
            with patch.object(settings, "AI_CONFIG_PATH", path):
                config = settings.load_ai_config()
        self.assertEqual("custom", config["assistant"]["model"])
        self.assertEqual(180, config["assistant"]["timeout_seconds"])
        self.assertEqual(24, config["rag"]["candidate_k"])
        self.assertEqual(24, config["assistant"]["rag"]["candidate_k"])
        self.assertEqual(12, config["assistant"]["rag"]["session_message_limit"])

    def test_assistant_rag_settings_are_independent_from_report_rag(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ai.yaml"
            path.write_text(
                "rag:\n  candidate_k: 10\n  final_k: 4\n"
                "assistant:\n  rag:\n    candidate_k: 30\n    final_k: 8\n",
                encoding="utf-8",
            )
            with patch.object(settings, "AI_CONFIG_PATH", path):
                config = settings.load_ai_config()
        self.assertEqual(10, config["rag"]["candidate_k"])
        self.assertEqual(4, config["rag"]["final_k"])
        self.assertEqual(30, config["assistant"]["rag"]["candidate_k"])
        self.assertEqual(8, config["assistant"]["rag"]["final_k"])

    def test_invalid_prompt_configuration_is_not_saved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prompt.yaml"
            original = "assistant:\n  system: '{context}'\n"
            path.write_text(original, encoding="utf-8")
            with patch.dict(configuration.CONFIG_FILES, {"prompt": path}):
                response = self.client.put(
                    "/api/config/prompt",
                    json={"content": "assistant:\n  system: sans-variable"},
                )
            self.assertEqual(400, response.status_code)
            self.assertEqual(original, path.read_text(encoding="utf-8"))

    def test_empty_sentence_stock_is_not_saved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sentences.yaml"
            path.write_text('sentences:\n  - "Phrase existante"\n', encoding="utf-8")
            with patch.dict(configuration.CONFIG_FILES, {"sentences": path}):
                response = self.client.put(
                    "/api/config/sentences", json={"content": "sentences: []"}
                )

            self.assertEqual(400, response.status_code)
            self.assertIn("Phrase existante", path.read_text(encoding="utf-8"))

    def test_missing_optional_sentence_file_can_be_opened(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sentences.yaml"
            with patch.dict(configuration.CONFIG_FILES, {"sentences": path}):
                response = self.client.get("/api/config/sentences")

        self.assertEqual(200, response.status_code)
        self.assertEqual("sentences: []\n", response.get_json()["content"])

    def test_saved_views_are_persisted_and_limited_to_five(self) -> None:
        view = {
            "categories": [],
            "priorities": [1, 2],
            "sources": [],
            "tags": ["llm"],
            "search": "",
            "sort": "published",
            "favorites_only": False,
            "compact": False,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "views.yaml"
            with patch.object(configuration, "VIEWS_PATH", path):
                for index in range(5):
                    response = self.client.post(
                        "/api/views", json={**view, "name": f"Vue {index}"}
                    )
                    self.assertEqual(201, response.status_code)
                refused = self.client.post("/api/views", json={**view, "name": "Vue 5"})
                stored = self.client.get("/api/views").get_json()

        self.assertEqual(400, refused.status_code)
        self.assertEqual(5, len(stored))

    def test_sqlite_flush_preserves_durable_feedback(self) -> None:
        with connect() as connection:
            connection.execute(
                """INSERT INTO articles
                (id,title,url,source,category,collected_at,score,tags)
                VALUES ('test','Test','https://example.com','Test','Test','now',1,'')"""
            )
            connection.execute("""INSERT OR REPLACE INTO signal_feedback
                (article_id,candidate,snapshot_json,created_at,updated_at)
                VALUES ('durable','good','{}','now','now')""")
        response = self.client.delete("/api/storage/sqlite")
        self.assertEqual(200, response.status_code)
        with connect() as connection:
            count = connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
            feedback = connection.execute(
                "SELECT candidate FROM signal_feedback WHERE article_id='durable'"
            ).fetchone()
        self.assertEqual(0, count)
        self.assertEqual("good", feedback["candidate"])

    def test_chroma_flush_removes_only_the_configured_data_index(self) -> None:
        chroma_path = configuration.DATABASE_PATH.parent / "chroma"
        chroma_path.mkdir()
        (chroma_path / "index").write_text("test", encoding="utf-8")
        with patch.object(
            configuration,
            "load_ai_config",
            return_value={"rag": {"chroma_path": str(chroma_path)}},
        ):
            response = self.client.delete("/api/storage/chroma")
        self.assertEqual(200, response.status_code)
        self.assertFalse(chroma_path.exists())


if __name__ == "__main__":
    unittest.main()
