"""Terminal chat UI that renders each agent step as a click-to-collapse panel."""

import asyncio
import os

import typer
from rich.markdown import Markdown
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Collapsible, Footer, Header, Input, Static

from . import agent as ag
from .config import DEFAULT_MODEL, ENABLED_CALLBACKS

app = typer.Typer(add_completion=False, help="Chat with a weather agent.")


@app.command()
def chat(model: str = typer.Option(DEFAULT_MODEL, help="OpenRouter model id.")):
    """Start an interactive weather chat."""
    if not os.getenv("OPENROUTER_API_KEY"):
        typer.secho("OPENROUTER_API_KEY is not set. Export it and try again.", fg="red")
        raise typer.Exit(1)
    WeatherApp(model).run()


class WeatherApp(App):
    """Chat transcript above, prompt below; reasoning and tool results start folded."""

    TITLE = "weather agent"
    BINDINGS = [("ctrl+c", "quit", "quit")]

    CSS = """
    #transcript { height: 1fr; padding: 0 1; }
    #prompt { dock: bottom; }

    Collapsible { border: none; padding: 0; margin: 0; }
    Collapsible > Contents { padding: 0 0 0 3; }
    .reasoning CollapsibleTitle { color: magenta; }
    .result CollapsibleTitle { color: $text-muted; }
    .answer CollapsibleTitle { color: green; text-style: bold; }

    .you { padding: 1 0 0 0; }
    .call, .thinking { padding: 0 0 0 2; }
    .note, .stats { color: $text-muted; }
    """

    def __init__(self, model: str):
        super().__init__()
        self.model = model
        self.sub_title = model
        self.pending: asyncio.Queue[str] = asyncio.Queue()

    def compose(self) -> ComposeResult:
        yield Header()
        yield VerticalScroll(id="transcript")
        yield Input(placeholder="ask about the weather…", id="prompt")
        yield Footer()

    def on_mount(self):
        self.query_one("#prompt", Input).focus()
        self.run_worker(self._converse(), exclusive=True)

    async def on_input_submitted(self, event: Input.Submitted):
        text = event.value.strip()
        if not text:
            return
        event.input.value = ""
        await self._write(Static(f"[bold cyan]you ›[/] {text}", classes="you"))
        self.pending.put_nowait(text)

    async def _converse(self):
        """Hold one MCP connection open for the whole app, driving a turn per prompt."""
        observability = ", ".join(ENABLED_CALLBACKS) if ENABLED_CALLBACKS else "none"
        prompt = self.query_one("#prompt", Input)

        async with ag.connect(self.model) as agent:
            await self._note(f"tools: {', '.join(_tool_names(agent))}")
            await self._note(f"observability: {observability}")
            if ENABLED_CALLBACKS:
                await self._note(f"session: {agent.session_id}")

            messages = ag.new_conversation()
            while True:
                messages.append({"role": "user", "content": await self.pending.get()})
                prompt.disabled = True  # one turn at a time, so steps stay in order
                try:
                    async for event in agent.run_turn(messages):
                        await self._render(event)
                finally:
                    prompt.disabled = False
                    prompt.focus()

    async def _render(self, event: object):
        match event:
            case ag.Reasoning(text):
                await self._panel("reasoning", Text(text), "reasoning")
            case ag.ModelThinking(text):
                await self._write(Static(Text(text, style="dim italic"), classes="thinking"))
            case ag.ToolCall(name, args):
                args_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
                await self._write(
                    Static(f"[yellow]→ call[/] [bold]{name}[/]([dim]{args_str}[/])", classes="call")
                )
            case ag.ToolResult(name, text):
                await self._panel(f"result · {name}", Markdown(text), "result")
            case ag.FinalAnswer(text):
                await self._panel("weather", Markdown(text), "answer", collapsed=False)
            case ag.Stats(tool_calls, prompt_tokens, completion_tokens, reasoning_tokens, cost):
                await self._write(
                    Static(
                        f"{tool_calls} tool call{'s' if tool_calls != 1 else ''} · "
                        f"{prompt_tokens + completion_tokens} tokens "
                        f"({prompt_tokens} in / {completion_tokens} out, "
                        f"{reasoning_tokens} reasoning) · ${cost:.4f}",
                        classes="stats",
                    )
                )

    async def _panel(self, title: str, body, css_class: str, collapsed: bool = True):
        await self._write(
            Collapsible(Static(body), title=title, collapsed=collapsed, classes=css_class)
        )

    async def _note(self, text: str):
        await self._write(Static(text, classes="note"))

    async def _write(self, widget):
        transcript = self.query_one("#transcript", VerticalScroll)
        await transcript.mount(widget)
        transcript.scroll_end(animate=False)


def _tool_names(agent: ag.Agent) -> list[str]:
    return [t["function"]["name"] for t in agent.tools]


def main():
    app()


if __name__ == "__main__":
    main()
