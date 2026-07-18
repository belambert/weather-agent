"""Unit tests for the pure (non-network) parts of the agent."""

from types import SimpleNamespace

from weather_agent import agent as ag
from weather_agent.config import SYSTEM_PROMPT


def test_new_conversation_seeds_system_prompt():
    convo = ag.new_conversation()
    assert convo == [{"role": "system", "content": SYSTEM_PROMPT}]


def test_result_text_joins_text_parts():
    result = SimpleNamespace(
        content=[
            SimpleNamespace(type="text", text="hello"),
            SimpleNamespace(type="image", text=""),
            SimpleNamespace(type="text", text="world"),
        ]
    )
    assert ag._result_text(result) == "hello\nworld"


def test_result_text_falls_back_when_no_text_parts():
    result = SimpleNamespace(content=[SimpleNamespace(type="image", data="...")])
    assert ag._result_text(result)  # non-empty string representation
