"""Terminal chat interface that renders each agent step as it happens."""

import asyncio
import os

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from . import agent as ag
from .config import DEFAULT_MODEL, ENABLED_CALLBACKS

app = typer.Typer(add_completion=False, help="Chat with a weather agent.")
console = Console()


@app.command()
def chat(model: str = typer.Option(DEFAULT_MODEL, help="OpenRouter model id.")):
    """Start an interactive weather chat."""
    if not os.getenv("OPENROUTER_API_KEY"):
        console.print("[bold red]OPENROUTER_API_KEY is not set.[/] Export it and try again.")
        raise typer.Exit(1)
    asyncio.run(_chat(model))


async def _chat(model: str):
    console.print(f"[bold]weather agent[/] · [dim]{model}[/] · type 'exit' to quit\n")
    observability = ", ".join(ENABLED_CALLBACKS) if ENABLED_CALLBACKS else "none"
    console.print(f"[dim]observability: {observability}[/]\n")
    messages = ag.new_conversation()

    async with ag.connect(model) as agent:
        console.print(f"[dim]connected to MCP server · tools: {', '.join(_tool_names(agent))}[/]\n")
        if ENABLED_CALLBACKS:
            console.print(f"[dim]session: {agent.session_id}[/]\n")
        while True:
            try:
                user = console.input("[bold cyan]you ›[/] ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not user:
                continue
            if user.lower() in {"exit", "quit"}:
                break

            messages.append({"role": "user", "content": user})
            async for event in agent.run_turn(messages):
                _render(event)
            console.print()

    console.print("[dim]bye[/]")


def _tool_names(agent: ag.Agent) -> list[str]:
    return [t["function"]["name"] for t in agent.tools]


def _render(event: object):
    match event:
        case ag.Reasoning(text):
            console.print(Panel(text, title="reasoning", border_style="magenta", expand=False))
        case ag.ModelThinking(text):
            console.print(f"[dim italic]{text}[/]")
        case ag.ToolCall(name, args):
            args_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
            console.print(f"  [yellow]→ call[/] [bold]{name}[/]([dim]{args_str}[/])")
        case ag.ToolResult(name, text):
            console.print(
                Panel(Markdown(text), title=f"result · {name}", border_style="dim", expand=False)
            )
        case ag.FinalAnswer(text):
            console.print(
                Panel(Markdown(text), title="weather", border_style="green", expand=False)
            )
        case ag.Stats(tool_calls, prompt_tokens, completion_tokens, reasoning_tokens, cost_usd):
            console.print(
                f"[dim]{tool_calls} tool call{'s' if tool_calls != 1 else ''} · "
                f"{prompt_tokens + completion_tokens} tokens "
                f"({prompt_tokens} in / {completion_tokens} out, "
                f"{reasoning_tokens} reasoning) · ${cost_usd:.4f}[/]"
            )


def main():
    app()


if __name__ == "__main__":
    main()
