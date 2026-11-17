# VGC Team Coach

A web chatbot that helps new players build a Pokémon VGC team for the **current format**
(Pokémon Champions, Regulation M-C). It picks six Pokémon with moves, items, abilities, natures and
Stat Points, checks that the team is legal, and explains the game plan, leads, and matchups.

The coach is Claude with tools that give it real data instead of guesses:

| Knowledge | Source | How it's used |
|---|---|---|
| Legal Pokémon, Megas, items, movepools, base stats | Pokémon Showdown's open data, baked into `data/format.json` | Legal lists are in the system prompt; details via tools |
| Current meta: usage %, win rates, common sets, cores, top teams | Pikalytics' machine-readable pages, fetched live and cached | `get_meta_overview`, `get_pokemon_usage` |
| Format rules (bring 4 of 6, Mega Evolution, 66 Stat Points, item clause…) | `scripts/build_data.py` | System prompt + team validator |
| Strategy and coaching approach | `app/prompt.py` | System prompt |

Every full team goes through `validate_team` before the player sees it; valid teams appear as cards
beside the chat with real Level 50 stats and a copyable Showdown export.

## Run locally

Requires Python 3.10+ and an [Anthropic API key](https://console.anthropic.com/).

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env   — then add your key
uvicorn app.server:app --reload
```

Open http://127.0.0.1:8000.

## Run free with a local model (Ollama)

Set `LLM_PROVIDER=ollama` in `.env` to run the same coach and tools on a local model. No key, no cost.

1. Install Ollama from https://ollama.com and start it.
2. `ollama pull llama3.1:8b` (or any model that supports tool calling; set `OLLAMA_MODEL` to match).
3. Put `LLM_PROVIDER=ollama` in `.env` and start the server as above.

Trade-offs: small local models give noticeably weaker team advice and sometimes skip the tools, and
this only works where Ollama is running, so it suits local use rather than a public deployment. If
the model runs out of memory, lower `OLLAMA_NUM_CTX` (default 16384).

## Run on Groq (hosted, has a free plan)

Set `LLM_PROVIDER=groq` to run the coach on a Groq-hosted open model. Unlike Ollama this works on a
public deployment.

1. Create a key at https://console.groq.com/keys.
2. In `.env`: `LLM_PROVIDER=groq` and `GROQ_API_KEY=...`.

The free plan's tokens-per-minute cap is small compared with what a full team build sends (legal
lists, usage data and movepools for six Pokémon), so on the free plan expect short questions to work
and full team builds to hit "quota used up" or "too large" errors. Check your real limits at
https://console.groq.com/settings/limits. Groq's API is OpenAI-compatible, so `GROQ_BASE_URL`,
`GROQ_MODEL` and `GROQ_API_KEY` can also point at another OpenAI-compatible provider.

## Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | `anthropic` (hosted Claude), `groq` (hosted) or `ollama` (local). |
| `GROQ_API_KEY` | – | Required when the provider is `groq`. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model ID; must support tool calling. |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Any OpenAI-compatible endpoint. |
| `ANTHROPIC_API_KEY` | – | Required when the provider is `anthropic`. |
| `OLLAMA_MODEL` | `llama3.1:8b` | Local model name; must support tool calling. |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Where Ollama is listening. |
| `OLLAMA_NUM_CTX` | `16384` | Context window for the local model. |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Use `claude-sonnet-5-5` or `claude-haiku-5-5` for lower cost. |
| `CLAUDE_EFFORT` | `medium` | `low` / `medium` / `high` — thinking depth vs. speed and cost. |
| `RATE_LIMIT_PER_HOUR` | `30` | Chat messages per visitor IP per hour. `0` disables. |
| `META_CACHE_HOURS` | `12` | How long Pikalytics pages are cached in memory. |

## Deploy

The app is one small container with no database (the browser keeps the conversation).

```bash
docker build -t vgc-coach .
docker run -p 8000:8000 -e ANTHROPIC_API_KEY=sk-ant-... vgc-coach
```

Any host that runs a Dockerfile works (Render, Fly.io, Railway, Cloud Run…): point it at this repo,
set `ANTHROPIC_API_KEY` as a secret, and it will listen on the platform's `PORT`. Without Docker, the
start command is `uvicorn app.server:app --host 0.0.0.0 --port $PORT`.

Every chat costs API tokens on your key, so keep the rate limit on for a public deployment and set a
spend limit in the Anthropic console.

## When the regulation changes

1. In `scripts/build_data.py`, update `FORMAT` (Pikalytics format id, name, dates) and `RULES` if
   they changed. `MOD = "champions"` always tracks Showdown's current regulation.
2. Run `python scripts/build_data.py` and commit the new `data/format.json`.
3. Restart the server.

Usage data needs no rebuild; it refreshes itself from Pikalytics.

## Project layout

```
app/
  server.py     FastAPI: serves web/, POST /api/chat (SSE stream), GET /api/info
  agent.py      Claude streaming tool-use loop + provider switch
  ollama_agent.py  Same loop on a local Ollama model
  groq_agent.py    Same loop on Groq (or any OpenAI-compatible API)
  tools.py      Tool schemas + dispatcher
  knowledge.py  Legal pool lookups, search, stat math, team validator
  meta.py       Pikalytics fetch + cache
  prompt.py     System prompt (rules, legal lists, coaching guidance)
web/            index.html, app.js, style.css (no build step)
scripts/build_data.py   Regenerates data/format.json
data/format.json        Legal Pokémon, items, moves for the current regulation
```

## Limits to know about

- The coach cannot run damage calculations; it reasons from real stats and usage data and says so.
- Item and move *effects* come from the model's own knowledge; legality, stats, and movepools come
  from data.
- Legality follows Pokémon Showdown's implementation of the regulation, which can briefly lag the
  official game after a rules update.

Not affiliated with Nintendo, Game Freak, or The Pokémon Company.
