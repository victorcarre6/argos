import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
import hermetic  # noqa: E402,F401  APP_ROOT hermétique

temporary_directory = tempfile.TemporaryDirectory()
os.environ.setdefault(
    "DATABASE_PATH", str(Path(temporary_directory.name) / "monitoring.db")
)

from feeds.collection import _refresh_ai_outputs  # noqa: E402
from feeds.database import connect, initialize  # noqa: E402
from rag.summary_agent import (  # noqa: E402
    PlannedSection,
    SummaryPlan,
    _annotate_citations,
    _build_graph,
    _normalize_plan,
    _new_priority_signals,
    _draft_node,
    _references_markdown,
    _source_block,
)


class SummaryAgentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        initialize()

    def test_report_context_contains_only_selected_signals(self) -> None:
        new = [
            {
                "title": "Nouveau",
                "source": "A",
                "url": "u1",
                "summary": "s",
                "priorité": 0,
                "published_at": "2026-08-18T08:00:00+00:00",
            }
        ]
        block = _source_block(new)
        self.assertIn("[1] [P0]", block)
        self.assertNotIn("CONTEXTE", block)
        references = _references_markdown(new)
        self.assertIn("[1 – P0] [Nouveau](u1) — A (18/08/2026)", references)

    def test_citations_receive_the_deterministic_priority_marker(self) -> None:
        signals = [{"priorité": 0}, {"priorité": 1}]
        text = _annotate_citations(
            "Urgent [1], puis contexte [2]. Inconnu [3].", signals
        )
        self.assertEqual("Urgent [1 – P0], puis contexte [2 – P1]. Inconnu [3].", text)

    def test_selection_keeps_only_the_forty_most_recent_publications(self) -> None:
        with connect() as connection:
            for index in range(41):
                timestamp = (
                    f"2099-08-{index // 24 + 10:02d}T{index % 24:02d}:00:00+00:00"
                )
                connection.execute(
                    """INSERT OR REPLACE INTO articles
                    (id,title,url,source,category,summary,published_at,collected_at,
                    first_seen_at,score,tags,view) VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
                    (
                        f"top-{index:02d}",
                        f"Signal {index}",
                        f"https://example.com/{index}",
                        "Source P1",
                        "Test",
                        "",
                        timestamp,
                        timestamp,
                        timestamp,
                        1,
                        "",
                    ),
                )
        config = {
            "collection": {"max_age_days": 7},
            "categories": [
                {"sources": [{"name": "Source P1", "priorité": 1, "enabled": True}]}
            ],
        }
        with (
            patch("rag.summary_agent.load_sources_config", return_value=config),
            patch(
                "rag.summary_agent.load_ai_config",
                return_value={"summary": {"top_n": 40}},
            ),
            patch(
                "rag.summary_agent.SUMMARY_PATH",
                Path(temporary_directory.name) / "missing-summary.md",
            ),
        ):
            signals = _new_priority_signals()
        self.assertEqual(40, len(signals))
        self.assertEqual("top-40", signals[0]["id"])
        self.assertNotIn("top-00", {signal["id"] for signal in signals})

    def test_selection_includes_priority_zero_sources(self) -> None:
        timestamp = "2099-09-01T10:00:00+00:00"
        with connect() as connection:
            connection.execute(
                """INSERT OR REPLACE INTO articles
                (id,title,url,source,category,summary,published_at,collected_at,
                first_seen_at,score,tags,view) VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
                (
                    "priority-zero-summary",
                    "Signal P0",
                    "https://example.com/p0",
                    "Source P0",
                    "Test",
                    "",
                    timestamp,
                    timestamp,
                    timestamp,
                    100,
                    "",
                ),
            )
        config = {
            "collection": {"max_age_days": 7},
            "categories": [{"sources": [{"name": "Source P0", "priorité": 0}]}],
        }
        with (
            patch("rag.summary_agent.load_sources_config", return_value=config),
            patch(
                "rag.summary_agent.load_ai_config",
                return_value={"summary": {"top_n": 40}},
            ),
            patch(
                "rag.summary_agent.SUMMARY_PATH",
                Path(temporary_directory.name) / "missing-p0-summary.md",
            ),
        ):
            signals = _new_priority_signals()
        selected = next(
            signal for signal in signals if signal["id"] == "priority-zero-summary"
        )
        self.assertEqual(0, selected["priorité"])

    def test_all_priority_zero_signals_are_kept_beyond_the_p1_limit(self) -> None:
        with connect() as connection:
            for index in range(2):
                timestamp = f"2099-09-02T1{index}:00:00+00:00"
                connection.execute(
                    """INSERT OR REPLACE INTO articles
                    (id,title,url,source,category,summary,published_at,collected_at,
                    first_seen_at,score,tags,view) VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
                    (
                        f"required-p0-{index}",
                        f"P0 requis {index}",
                        f"https://example.com/required-p0-{index}",
                        "Source P0",
                        "Test",
                        "",
                        timestamp,
                        timestamp,
                        timestamp,
                        100,
                        "",
                    ),
                )
        config = {
            "collection": {"max_age_days": 7},
            "categories": [
                {
                    "sources": [
                        {"name": "Source P0", "priorité": 0},
                        {"name": "Source P1", "priorité": 1},
                    ]
                }
            ],
        }
        with (
            patch("rag.summary_agent.load_sources_config", return_value=config),
            patch(
                "rag.summary_agent.load_ai_config",
                return_value={"summary": {"top_n": 1}},
            ),
            patch(
                "rag.summary_agent.SUMMARY_PATH",
                Path(temporary_directory.name) / "missing-required-p0-summary.md",
            ),
        ):
            signals = _new_priority_signals()
        p0_signals = [signal for signal in signals if signal["priorité"] == 0]
        p1_signals = [signal for signal in signals if signal["priorité"] == 1]
        self.assertGreaterEqual(len(p0_signals), 2)
        self.assertLessEqual(len(p1_signals), 1)

    def test_report_excludes_minor_releases_even_when_priority_zero(self) -> None:
        timestamp = "2099-09-03T10:00:00+00:00"
        with connect() as connection:
            connection.execute(
                """INSERT OR REPLACE INTO articles
                (id,title,url,source,category,summary,published_at,collected_at,
                first_seen_at,score,tags,view,release_importance,release_reason)
                VALUES
                ('report-major-release','Framework 5.0.0','https://example.com/major',
                'Report Releases','Test','',?,?,?,?,?,1,'major','stable_major_version'),
                ('report-patch-release','Framework 5.0.1','https://example.com/patch',
                'Report Releases','Test','',?,?,?,?,?,1,'patch','patch_version')""",
                (
                    timestamp,
                    timestamp,
                    timestamp,
                    100,
                    "releases",
                    timestamp,
                    timestamp,
                    timestamp,
                    100,
                    "releases",
                ),
            )
        config = {
            "collection": {"max_age_days": 7},
            "categories": [{"sources": [{"name": "Report Releases", "priorité": 0}]}],
        }
        with (
            patch("rag.summary_agent.load_sources_config", return_value=config),
            patch(
                "rag.summary_agent.load_ai_config",
                return_value={"summary": {"top_n": 40}},
            ),
            patch(
                "rag.summary_agent.SUMMARY_PATH",
                Path(temporary_directory.name) / "missing-release-summary.md",
            ),
        ):
            selected_ids = {signal["id"] for signal in _new_priority_signals()}
        self.assertIn("report-major-release", selected_ids)
        self.assertNotIn("report-patch-release", selected_ids)

    def test_graph_stops_without_new_priority_signals(self) -> None:
        with patch("rag.summary_agent._new_priority_signals", return_value=[]):
            result = _build_graph().invoke({})
        self.assertEqual([], result["signals"])
        self.assertNotIn("document", result)

    def test_plan_numbers_main_sections_then_reserves_five_for_other(self) -> None:
        signals = [{"id": str(index), "title": f"Signal {index}"} for index in range(4)]
        plan = SummaryPlan(
            sections=[
                PlannedSection(
                    title="Sujet A", overview="Résumé A", signal_ids=["0", "1"]
                ),
                PlannedSection(title="Sujet B", overview="Résumé B", signal_ids=["2"]),
            ]
        )

        sections = _normalize_plan(plan, signals)

        self.assertEqual([1, 2, 5], [section["number"] for section in sections])
        self.assertEqual(["3"], sections[-1]["signal_ids"])

    def test_each_planned_part_uses_only_selected_signals_for_generation(self) -> None:
        signals = [
            {
                "id": "1",
                "title": "Signal A",
                "source": "Source",
                "url": "https://example.com/a",
                "summary": "Résumé A",
                "priorité": 0,
                "published_at": "2026-08-18T08:00:00+00:00",
            },
            {
                "id": "2",
                "title": "Signal B",
                "source": "Source",
                "url": "https://example.com/b",
                "summary": "Résumé B",
                "priorité": 1,
                "published_at": "2026-08-17T08:00:00+00:00",
            },
        ]
        model = Mock()
        model.invoke.return_value.content = "Analyse globale [1]."
        with (
            patch("rag.summary_agent.chat_model", return_value=model),
            patch("rag.summary_agent.load_prompt", return_value="instruction"),
        ):
            result = _draft_node(
                {
                    "signals": signals,
                    "sections": [
                        {
                            "number": 1,
                            "title": "Points clés",
                            "overview": "Deux signaux.",
                            "signal_ids": ["1", "2"],
                        },
                        {
                            "number": 5,
                            "title": "Autre",
                            "overview": "Aucun autre signal.",
                            "signal_ids": [],
                        },
                    ],
                }
            )
        model.invoke.assert_called_once_with("instruction")
        self.assertEqual("Points clés", result["drafts"][0]["title"])
        self.assertIn("[1 – P0]", result["drafts"][0]["content"])

    def test_summary_runs_even_when_rag_indexing_fails(self) -> None:
        errors = []
        expected = {"generated": True, "signals": 2, "sections": 1}
        with (
            patch("rag.indexing.sync_index", side_effect=RuntimeError("ollama-host down")),
            patch("rag.indexing.index_status", return_value={"pending": True}),
            patch(
                "rag.summary_agent.generate_summary", return_value=expected
            ) as generate,
            patch(
                "system.telegram.send_summary_if_pending",
                return_value={"sent": True, "messages": 1},
            ) as send,
        ):
            _index, summary, telegram = _refresh_ai_outputs(errors)
        self.assertEqual(expected, summary)
        self.assertTrue(telegram["sent"])
        generate.assert_called_once()
        send.assert_called_once()
        self.assertIn("Index RAG: ollama-host down", errors)

        with (
            patch("rag.indexing.sync_index", return_value={"indexed": 2}),
            patch("rag.summary_agent.generate_summary", return_value=expected),
            patch(
                "system.telegram.send_summary_if_pending",
                return_value={"sent": True, "messages": 1},
            ) as send,
        ):
            _index, summary, telegram = _refresh_ai_outputs([])
        self.assertEqual(expected, summary)
        self.assertTrue(telegram["sent"])
        send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
