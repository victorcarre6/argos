"""Régressions SQLite et HTTP pour le cycle de collecte (docs/wiki/components/collection-pipeline.md)."""

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from flask import Flask

from feeds import collection, database, routes
from system.state import collection_state, empty_job_state


class CollectionRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.object(database, "DATABASE_PATH", Path(temp) / "test.db")
        )
        self.enterContext(patch.dict(collection_state, empty_job_state(), clear=True))
        self.enterContext(
            patch.object(
                collection, "load_sources_config", return_value={"categories": []}
            )
        )
        self.enterContext(
            patch.object(collection, "load_profile_config", return_value={})
        )
        self.ai_outputs = self.enterContext(
            patch.object(
                collection, "_refresh_ai_outputs", return_value=({}, None, None)
            )
        )
        database.initialize()
        app = Flask(__name__)
        app.register_blueprint(routes.blueprint)
        self.client = app.test_client()
        self.threads = []

        def track_thread(*args, **kwargs):
            thread = threading.Thread(*args, **kwargs)
            self.threads.append(thread)
            return thread

        self.enterContext(patch.object(routes, "threading", Mock(Thread=track_thread)))
        self.addCleanup(self.join_workers)

    def join_workers(self):
        for thread in self.threads:
            thread.join(5)
            self.assertFalse(thread.is_alive())

    def runs(self):
        return self.client.get("/api/collection/runs").get_json()["runs"]

    def test_sqlite_creation_failure_allows_next_post(self):
        with database.connect() as conn:
            conn.execute("""CREATE TRIGGER fail_insert BEFORE INSERT ON collection_runs
                BEGIN SELECT RAISE(FAIL, 'disk'); END""")
        self.assertEqual(self.client.post("/api/refresh").status_code, 202)
        self.join_workers()
        with database.connect() as conn:
            conn.execute("DROP TRIGGER fail_insert")
        state = self.client.get("/api/refresh").get_json()
        self.assertFalse(state["running"])
        self.assertIn("disk", state["error"])
        self.assertEqual(self.runs(), [])

        self.assertEqual(self.client.post("/api/refresh").status_code, 202)
        self.join_workers()
        self.assertEqual([row["status"] for row in self.runs()], ["completed"])

    def test_thread_start_failure_allows_next_post(self):
        with patch.object(
            routes.threading,
            "Thread",
            return_value=Mock(start=Mock(side_effect=RuntimeError("thread"))),
        ):
            response = self.client.post("/api/refresh")
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.get_json()["running"])
        self.assertIn("thread", response.get_json()["error"])

        self.assertEqual(self.client.post("/api/refresh").status_code, 202)
        self.join_workers()
        self.assertEqual([row["status"] for row in self.runs()], ["completed"])

    def test_simultaneous_posts_start_only_one_worker(self):
        barrier = threading.Barrier(2)
        release = threading.Event()
        collecting = threading.Event()

        def load_config():
            collecting.set()
            if not release.wait(5):
                raise AssertionError("HTTP concurrency test timed out")
            return {"categories": []}

        def start_collection():
            barrier.wait(5)
            with self.client.application.test_client() as client:
                return client.post("/api/refresh").status_code

        with patch.object(collection, "load_sources_config", side_effect=load_config):
            with ThreadPoolExecutor(2) as executor:
                responses = [executor.submit(start_collection) for _ in range(2)]
                try:
                    self.assertEqual(
                        [response.result(5) for response in responses], [202, 202]
                    )
                    self.assertTrue(collecting.wait(5))
                    self.assertEqual(
                        [row["status"] for row in self.runs()], ["running"]
                    )
                    self.assertEqual(len(self.threads), 1)
                finally:
                    release.set()
            self.join_workers()

    def test_second_post_during_finalization_does_not_create_another_active_run(self):
        finishing = threading.Event()
        release = threading.Event()
        original = collection._finish_run

        def finish(*args, **kwargs):
            finishing.set()
            if not release.wait(5):
                raise AssertionError("finalization test timed out")
            return original(*args, **kwargs)

        self.enterContext(patch.object(collection, "_finish_run", side_effect=finish))
        self.assertEqual(self.client.post("/api/refresh").status_code, 202)
        try:
            self.assertTrue(finishing.wait(5))
            self.assertEqual(self.client.post("/api/refresh").status_code, 202)
            self.assertEqual([row["status"] for row in self.runs()], ["running"])
            self.assertEqual(len(self.threads), 1)
        finally:
            release.set()
        self.join_workers()
        self.assertEqual([row["status"] for row in self.runs()], ["completed"])

    def test_resolve_replays_ai_outputs_without_fetching(self):
        fetch = self.enterContext(patch.object(collection, "fetch_source"))
        self.assertEqual(self.client.post("/api/collection/resolve").status_code, 202)
        self.join_workers()

        (run,) = self.runs()
        self.assertEqual((run["trigger"], run["status"]), ("resolve", "completed"))
        self.ai_outputs.assert_called_once()
        fetch.assert_not_called()
        collection.load_sources_config.assert_not_called()
        self.assertFalse(self.client.get("/api/refresh").get_json()["running"])

    def test_resolve_records_ai_errors(self):
        def failing_outputs(errors):
            errors.append("AI Summary: model not found")
            return {}, None, None

        self.ai_outputs.side_effect = failing_outputs
        self.client.post("/api/collection/resolve")
        self.join_workers()

        (run,) = self.runs()
        self.assertEqual(run["status"], "completed_with_errors")
        self.assertEqual(run["result"]["errors"], ["AI Summary: model not found"])

    def test_resolve_during_collection_starts_no_worker(self):
        collection_state["running"] = True
        self.assertEqual(self.client.post("/api/collection/resolve").status_code, 202)
        self.assertEqual(self.threads, [])
        self.assertEqual(self.runs(), [])

    def test_resolve_crash_allows_next_post(self):
        self.ai_outputs.side_effect = RuntimeError("chroma")
        self.client.post("/api/collection/resolve")
        self.join_workers()
        state = self.client.get("/api/refresh").get_json()
        self.assertFalse(state["running"])
        self.assertIn("chroma", state["error"])
        self.assertEqual([row["status"] for row in self.runs()], ["failed"])

        self.ai_outputs.side_effect = None
        self.assertEqual(self.client.post("/api/refresh").status_code, 202)
        self.join_workers()
        self.assertEqual(
            [row["status"] for row in self.runs()], ["completed", "failed"]
        )

    def test_startup_reconciles_only_running_rows(self):
        completed = collection._start_run("manual")
        collection._finish_run(completed, "completed")
        collection._start_run("systemd")
        database.initialize()
        interrupted, completed = self.runs()
        self.assertEqual(interrupted["status"], "interrupted")
        self.assertTrue(interrupted["finished_at"])
        self.assertTrue(interrupted["error"])
        self.assertEqual(completed["status"], "completed")

    def test_prune_falls_back_to_collected_at_for_empty_and_missing_dates(self):
        now = datetime.now(timezone.utc)
        recent = now.isoformat()
        old = (now - timedelta(days=10)).isoformat()
        with database.connect() as conn:
            conn.executemany(
                """INSERT INTO articles
                (id,title,url,source,category,score,tags,published_at,collected_at)
                VALUES (?,'title','url','source','category',0,'',?,?)""",
                [
                    ("recent-empty", "", recent),
                    ("recent-null", None, recent),
                    ("old-empty", "", old),
                    ("old-null", None, old),
                    ("old-published", old, recent),
                ],
            )
        self.assertEqual(
            collection._prune_articles({"storage": {"retention_days": 2}}), 3
        )
        with database.connect() as conn:
            remaining = {row["id"] for row in conn.execute("SELECT id FROM articles")}
        self.assertEqual(remaining, {"recent-empty", "recent-null"})
