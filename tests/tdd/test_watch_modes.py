"""Isolation des instances et configuration : docs/wiki/concepts/watch-modes.md."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from rag.prompts import validate_prompt_config, validate_report_template
from system.configuration import validate, validate_profile, validate_views

ROOT = Path(__file__).resolve().parents[2]
CYBER_CONFIG = ROOT / "config/cyber"

# Chaque appel importe le backend dans un processus indépendant, comme Compose.
PROBE = """
import json
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from unittest.mock import Mock, patch

from app import app
from feeds.collection import collect
from feeds.database import initialize
from system.settings import DATABASE_PATH, SUMMARY_PATH, load_ai_config
from system.state import collection_state
from system.telegram import _offset_path

initialize()
client = app.test_client()
action, mode = sys.argv[1:]
if action == 'collect':
    date = format_datetime(datetime.now(timezone.utc))
    response = Mock(status_code=200, content=f'''<rss version="2.0"><channel>
        <title>Mixed feed</title>
        <item><title>IA model training benchmark</title>
        <pubDate>{date}</pubDate>
        <link>https://example.test/ai</link></item>
        <item><title>Cyber customer data breach</title>
        <pubDate>{date}</pubDate>
        <link>https://example.test/cyber</link></item>
        </channel></rss>'''.encode())
    with patch('feeds.collection.requests.get', return_value=response):
        with patch('feeds.collection._refresh_ai_outputs', return_value=(None, None, None)):
            collect('systemd')
    assert not collection_state['error'], collection_state
    articles = client.get('/api/articles').get_json()['articles']
    assert articles, collection_state
    selected = next(article for article in articles if 'Cyber' in article['title'])
    result = client.patch('/api/articles/' + selected['id'] + '/feedback',
                          json={'candidate': 'good'})
    assert result.status_code == 200
    result = client.post('/api/views', json={
        'name': mode, 'categories': [], 'priorities': [], 'sources': [], 'tags': [],
        'search': '', 'sort': 'published', 'favorites_only': False, 'compact': True,
    })
    assert result.status_code == 201
    SUMMARY_PATH.write_text('# ' + mode, encoding='utf-8')
    _offset_path().write_text(mode, encoding='utf-8')
elif action == 'flush':
    assert client.delete('/api/storage/sqlite').status_code == 200
    assert client.delete('/api/storage/chroma').status_code == 200

print(json.dumps({
    'articles': client.get('/api/articles').get_json()['articles'],
    'favorites': client.get('/api/articles/favorites').get_json()['articles'],
    'views': client.get('/api/views').get_json(),
    'summary': client.get('/api/summary').get_json()['content'],
    'runs': client.get('/api/collection/runs').get_json()['runs'],
    'offset': _offset_path().read_text(encoding='utf-8'),
    'database': str(DATABASE_PATH),
    'chroma': load_ai_config()['rag']['chroma_path'],
}))
"""


class WatchModesTest(unittest.TestCase):
    def test_cyber_configuration_is_complete_and_accepts_all_topics(self):
        sources = yaml.safe_load((CYBER_CONFIG / "sources.yml").read_text())
        profile = yaml.safe_load((CYBER_CONFIG / "profile.yaml.example").read_text())
        prompts = yaml.safe_load((CYBER_CONFIG / "prompt.yaml").read_text())
        views = yaml.safe_load((CYBER_CONFIG / "views.yaml").read_text())
        template = (CYBER_CONFIG / "report_template.md.example").read_text()
        self.assertEqual([], validate(sources))
        self.assertEqual([], validate_profile(profile))
        self.assertEqual([], validate_prompt_config(prompts))
        self.assertEqual([], validate_report_template(template))
        self.assertEqual([], validate_views(views))
        self.assertFalse(any(profile["filter"].values()))

    def test_compose_keeps_ai_and_cyber_mounts_and_tokens_separate(self):
        compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
        ai = compose["services"]["api"]
        cyber = compose["services"]["api-cyber"]
        self.assertEqual(ai["build"], cyber["build"])
        self.assertIn("./data:/app/data", ai["volumes"])
        self.assertIn("./data-cyber:/app/data", cyber["volumes"])
        self.assertIn("./config/cyber:/app/config", cyber["volumes"])
        self.assertNotEqual(
            ai["environment"]["TELEGRAM_BOT_TOKEN"],
            cyber["environment"]["TELEGRAM_BOT_TOKEN"],
        )
        self.assertNotIn("ports", cyber)

    def test_cyber_schedule_is_one_hour_after_ai(self):
        schedules = []
        for filename in ("argos-collect.timer", "argos-cyber-collect.timer"):
            lines = (ROOT / "systemd" / filename).read_text().splitlines()
            calendar = next(line for line in lines if line.startswith("OnCalendar="))
            time = calendar.rsplit(" ", 1)[1]
            schedules.append(datetime.strptime(time, "%H:%M:%S"))
        self.assertEqual(timedelta(hours=1), schedules[1] - schedules[0])

    def test_collection_feedback_reports_and_purges_are_isolated(self):
        with tempfile.TemporaryDirectory() as directory:
            roots = {mode: Path(directory) / mode for mode in ("ai", "cyber")}
            snapshots = {}
            for mode, root in roots.items():
                # configurations et stores propres à chaque instance
                config = root / "config"
                config.mkdir(parents=True)
                sources = {
                    "categories": [
                        {
                            "name": "Sécurité",
                            "sources": [
                                {
                                    "name": "Fixture",
                                    "url": "https://example.test/feed",
                                    "keys": ["Cybersécurité"],
                                    "priorité": 1,
                                }
                            ],
                        }
                    ],
                    "tags": {"securite": ["cyber"]},
                    "collection": {"max_age_days": 14},
                    "storage": {"retention_days": 60},
                }
                (config / "sources.yml").write_text(yaml.safe_dump(sources))
                profile = (
                    {"filter": {"include_keywords": ["cyber"]}}
                    if mode == "cyber"
                    else {}
                )
                (config / "profile.yaml").write_text(yaml.safe_dump(profile))
                snapshots[mode] = self.probe(root, "collect", mode)

            # la même URL existe dans les deux bases, avec des états indépendants
            ai, cyber = snapshots["ai"], snapshots["cyber"]
            self.assertEqual(2, len(ai["articles"]))
            self.assertEqual(
                ["Cyber customer data breach"], [a["title"] for a in cyber["articles"]]
            )
            self.assertEqual(ai["favorites"][0]["id"], cyber["favorites"][0]["id"])
            self.assertNotEqual(ai["database"], cyber["database"])
            self.assertNotEqual(ai["chroma"], cyber["chroma"])
            for mode, snapshot in snapshots.items():
                self.assertEqual("# " + mode, snapshot["summary"])
                self.assertEqual(mode, snapshot["offset"])
                self.assertEqual(mode, snapshot["views"][0]["name"])
                self.assertEqual("completed", snapshot["runs"][0]["status"])
                chroma = Path(snapshot["chroma"])
                chroma.mkdir()
                (chroma / "sentinel").write_text(mode)

            flushed = self.probe(roots["cyber"], "flush", "cyber")
            self.assertEqual([], flushed["articles"])
            self.assertFalse(Path(cyber["chroma"]).exists())
            self.assertEqual(ai, self.probe(roots["ai"], "read", "ai"))
            self.assertEqual("ai", (Path(ai["chroma"]) / "sentinel").read_text())

    def probe(self, root, action, mode):
        # seules les valeurs de chemins de cette fixture sont transmises au backend
        environment = {
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(ROOT / "backend"),
            "APP_ROOT": str(root),
            "LOG_DIR": str(root / "logs"),
        }
        result = subprocess.run(
            [sys.executable, "-c", PROBE, action, mode],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(0, result.returncode, result.stderr)

        return json.loads(result.stdout)


if __name__ == "__main__":
    unittest.main()
