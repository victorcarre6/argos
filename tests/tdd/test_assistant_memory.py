import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
import hermetic  # noqa: E402,F401  APP_ROOT hermétique

from langchain_core.messages import AIMessage  # noqa: E402

from rag import agent  # noqa: E402


class AssistantMemoryTest(unittest.TestCase):
    def _history_sizes(self, session_id: str, **options) -> list[int]:
        """Ask ten questions and return the message count sent to the model."""
        sizes = []

        def invoke(messages):
            # sans le message système
            sizes.append(len(messages) - 1)
            return AIMessage(content="réponse")

        model = SimpleNamespace(invoke=invoke)
        with (
            patch("rag.agent.retrieve", return_value=[]),
            patch("rag.agent.chat_model", return_value=model),
        ):
            for number in range(10):
                agent.answer(f"question {number}", session_id, **options)
        agent.clear_session(session_id)

        return sizes

    def test_message_limit_keeps_three_exchanges_and_the_question(self) -> None:
        sizes = self._history_sizes("telegram-test", message_limit=7)

        self.assertEqual([1, 3, 5, 7, 7], sizes[:5])
        self.assertEqual(7, sizes[-1])

    def test_web_session_keeps_the_configured_limit(self) -> None:
        sizes = self._history_sizes("web-test")

        self.assertEqual(12, sizes[-1])


if __name__ == "__main__":
    unittest.main()
