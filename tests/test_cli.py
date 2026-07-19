"""UI tests driving the Textual app against a stubbed agent (no network, no MCP)."""

from contextlib import asynccontextmanager

import pytest
from textual.widgets import Collapsible

from weather_agent import agent as ag
from weather_agent.cli import WeatherApp

EVENTS = [
    ag.Reasoning("resolve the location first"),
    ag.ToolCall("search_location", {"query": "Paris"}),
    ag.ToolResult("search_location", "Paris, Ile-de-France (48.85, 2.35)"),
    ag.FinalAnswer("Partly cloudy, 20°C."),
    ag.Stats(
        tool_calls=1, prompt_tokens=350, completion_tokens=62, reasoning_tokens=18, cost_usd=0.0002
    ),
]


class FakeAgent:
    tools = [{"function": {"name": "search_location"}}]
    session_id = "fake-session"

    async def run_turn(self, messages):
        for event in EVENTS:
            yield event


@pytest.fixture
def app(monkeypatch):
    @asynccontextmanager
    async def connect(model):
        yield FakeAgent()

    monkeypatch.setattr(ag, "connect", connect)
    return WeatherApp("fake-model")


async def _ask(pilot, text):
    await pilot.click("#prompt")
    await pilot.press(*text, "enter")
    await pilot.pause()


async def test_turn_renders_a_collapsible_per_panel(app):
    async with app.run_test() as pilot:
        await _ask(pilot, "paris")
        titles = [c.title for c in app.query(Collapsible)]
        assert titles == ["reasoning", "result · search_location", "weather"]


async def test_reasoning_and_results_start_collapsed_answer_does_not(app):
    async with app.run_test() as pilot:
        await _ask(pilot, "paris")
        collapsed = {c.title: c.collapsed for c in app.query(Collapsible)}
        assert collapsed == {
            "reasoning": True,
            "result · search_location": True,
            "weather": False,
        }


async def test_clicking_a_title_toggles_the_panel(app):
    async with app.run_test() as pilot:
        await _ask(pilot, "paris")
        panel = app.query(Collapsible).first()

        await pilot.click(panel.query_one("CollapsibleTitle"))
        assert not panel.collapsed

        await pilot.click(panel.query_one("CollapsibleTitle"))
        assert panel.collapsed


async def test_empty_submission_is_ignored(app):
    async with app.run_test() as pilot:
        await _ask(pilot, "   ")
        assert not app.query(Collapsible)
