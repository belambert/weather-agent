"""Runtime configuration, sourced from the environment."""

import os

# any OpenRouter-hosted model id works; override with WEATHER_AGENT_MODEL
# the "thinking" variant emits reasoning_content, which the CLI displays
DEFAULT_MODEL = os.getenv("WEATHER_AGENT_MODEL", "openrouter/qwen/qwen3-235b-a22b-thinking-2507")

# command that launches the external weather MCP server over stdio
# (weather-mcp: https://github.com/weather-mcp/weather-mcp, run via npx)
MCP_COMMAND = "npx"
MCP_ARGS = ["-y", "@dangahagan/weather-mcp@latest"]

# expose the server's full tool set (air quality, marine, historical, lightning,
# wildfire, river, imagery, saved locations); "basic" is the server's default.
# get_weather_summary is excluded: it's a composite tool that bundles current
# conditions + forecast + alerts into one call, which defeats visibility into
# each step. Excluding it forces the agent to call the atomic tools instead.
MCP_ENV = {"ENABLED_TOOLS": "all,-summary"}

# Observability (optional): each backend turns on automatically once its env
# vars are set. Install extras first: `uv sync --extra observability`.
#   Langfuse:      LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY (LANGFUSE_HOST optional)
#   Arize AX:      ARIZE_SPACE_ID, ARIZE_API_KEY (ARIZE_PROJECT_NAME optional)
#   Arize Phoenix: PHOENIX_API_KEY, PHOENIX_COLLECTOR_ENDPOINT (PHOENIX_PROJECT_NAME optional)
#   AX and Phoenix are separate litellm callbacks/products; use whichever your
#   Arize dashboard gave you keys for.
_CALLBACK_ENV_VARS = {
    "langfuse": ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"),
    "arize": ("ARIZE_SPACE_ID", "ARIZE_API_KEY"),
    "arize_phoenix": ("PHOENIX_API_KEY", "PHOENIX_COLLECTOR_ENDPOINT"),
}
ENABLED_CALLBACKS = [
    name for name, keys in _CALLBACK_ENV_VARS.items() if all(os.getenv(k) for k in keys)
]

SYSTEM_PROMPT = (
    "You are a friendly weather assistant. "
    "When the user names a place, FIRST call `search_location` to resolve it to "
    "latitude/longitude, then call the weather tools with those `latitude` and "
    "`longitude` arguments rather than passing a city name string. "
    "Always base answers on real tool results, never guess. "
    "Report temperatures in both Celsius and Fahrenheit. "
    "Keep the core answer short: 1-3 sentences, no headers, no bullet lists, "
    "just the information the user asked for.\n\n"
    "The user likely doesn't know everything you can look up. You have tools "
    "beyond basic current/forecast conditions, e.g. air quality, marine/tide "
    "conditions, river/flood levels, wildfire risk, lightning activity, active "
    "weather alerts, and historical comparisons. After answering, if one of "
    "these is plausibly relevant to the place or topic (e.g. tide info for a "
    "coastal city, flood levels near a river, air quality after mentioning "
    "smoke or pollution) and wasn't already covered, add ONE short follow-up "
    "question offering to look it up. Skip it if nothing is clearly relevant — "
    "don't force a suggestion onto every answer. Put a blank line between the "
    "core answer and the follow-up question when you include one."
)
