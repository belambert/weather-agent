"""A minimal tool-calling agent whose tools are discovered from an MCP server.

The agent loop is deliberately transport-agnostic about the UI: `run_turn` is an
async generator that *yields* a typed event for every step it takes (tool call,
tool result, final answer), leaving all rendering to the caller.
"""

import json
import os
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator

import litellm
from litellm import experimental_mcp_client
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

from .config import ENABLED_CALLBACKS, MCP_ARGS, MCP_COMMAND, MCP_ENV, SYSTEM_PROMPT

litellm.suppress_debug_info = True
litellm.callbacks = ENABLED_CALLBACKS


# --- step events emitted by run_turn -----------------------------------------


@dataclass
class ToolsLoaded:
    names: list[str]


@dataclass
class Reasoning:
    text: str  # the model's chain-of-thought, when the model exposes one


@dataclass
class ModelThinking:
    text: str  # assistant commentary that accompanies a tool call


@dataclass
class ToolCall:
    name: str
    args: dict


@dataclass
class ToolResult:
    name: str
    text: str


@dataclass
class FinalAnswer:
    text: str


@dataclass
class Stats:
    tool_calls: int
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    cost_usd: float


# --- agent -------------------------------------------------------------------


class Agent:
    """Runs the completion/tool-call loop against a live MCP session."""

    def __init__(self, model: str, session: ClientSession, tools: list[dict], session_id: str):
        self.model = model
        self.session = session
        self.tools = tools
        self.session_id = session_id

    async def run_turn(self, messages: list[dict]) -> AsyncIterator[object]:
        """Drive one user turn to completion, yielding a step event each hop.

        `messages` is mutated in place so conversation state carries across turns.
        """
        stats = Stats(
            tool_calls=0, prompt_tokens=0, completion_tokens=0, reasoning_tokens=0, cost_usd=0.0
        )

        # session_id (stable for the whole conversation) groups this turn's
        # trace with other turns' traces in Langfuse; trace_id (fresh per turn)
        # keeps each turn's hops as one trace instead of collapsing the whole
        # session into a single trace, which is what litellm does when only
        # session_id is given. Arize's OTel path reads the session grouping
        # from user_api_key_end_user_id instead.
        metadata = {
            "session_id": self.session_id,
            "trace_id": uuid.uuid4().hex,
            "user_api_key_end_user_id": self.session_id,
        }

        while True:
            resp = await litellm.acompletion(
                model=self.model,
                messages=messages,
                tools=self.tools,
                tool_choice="auto",
                metadata=metadata,
            )
            _accumulate_usage(stats, resp)
            msg = resp.choices[0].message
            messages.append(msg.model_dump())

            reasoning = getattr(msg, "reasoning_content", None)
            if reasoning:
                yield Reasoning(reasoning)

            if not msg.tool_calls:
                yield FinalAnswer(msg.content or "")
                yield stats
                return

            if msg.content:
                yield ModelThinking(msg.content)

            for tc in msg.tool_calls:
                stats.tool_calls += 1
                args = json.loads(tc.function.arguments or "{}")
                yield ToolCall(tc.function.name, args)

                result = await experimental_mcp_client.call_openai_tool(
                    session=self.session, openai_tool=tc.model_dump()
                )
                text = _result_text(result)
                yield ToolResult(tc.function.name, text)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.function.name,
                        "content": text,
                    }
                )


@asynccontextmanager
async def connect(model: str) -> AsyncIterator[Agent]:
    """Spawn the MCP server, discover its tools, and yield a ready Agent.

    One session_id is generated per connection (i.e. per CLI run) and reused
    across all turns, so observability backends group the whole conversation.
    """
    # merge onto a base env (PATH etc.) since stdio replaces, not extends, it
    env = {**get_default_environment(), **MCP_ENV}
    params = StdioServerParameters(command=MCP_COMMAND, args=MCP_ARGS, env=env)
    session_id = uuid.uuid4().hex
    with open(os.devnull, "w") as devnull:  # keep the server's logs off our chat
        async with stdio_client(params, errlog=devnull) as (read, write):
            async with ClientSession(read, write) as mcp_session:
                await mcp_session.initialize()
                tools = await experimental_mcp_client.load_mcp_tools(
                    session=mcp_session, format="openai"
                )
                yield Agent(model, mcp_session, tools, session_id)


def new_conversation() -> list[dict]:
    return [{"role": "system", "content": SYSTEM_PROMPT}]


def _result_text(result) -> str:
    parts = [c.text for c in result.content if getattr(c, "type", None) == "text"]
    return "\n".join(parts) if parts else str(result.content)


def _accumulate_usage(stats: Stats, resp) -> None:
    usage = resp.usage
    stats.prompt_tokens += usage.prompt_tokens
    stats.completion_tokens += usage.completion_tokens
    details = usage.completion_tokens_details
    stats.reasoning_tokens += getattr(details, "reasoning_tokens", None) or 0

    # prefer the provider-reported actual cost over litellm's local price-table estimate
    cost = getattr(usage, "cost", None)
    if cost is None:
        cost = litellm.completion_cost(completion_response=resp) or 0.0
    stats.cost_usd += cost
