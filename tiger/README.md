# Tiger Cloud integration — MLH "Integrate Tiger Cloud with your AI Agent"

This adapts the stock backtester for the MLH Global Hack Week challenge
**"Integrate Tiger Cloud with your AI Agent with the Tiger CLI and MCP"**:
the bundled NVDAX / TSLAX 5-minute OHLCV data lives in a Tiger Cloud
(TimescaleDB) service, and an AI agent queries and analyses it through
Tiger MCP — no SQL knowledge needed on the agent's side.

Challenge: https://www.mlh.com/events/global-hack-week-open-source-week-1e/challenges/01a2416b-8e2c-a4d3-9905-2989569ea7db
Quickstart: https://www.tigerdata.com/docs/get-started/quickstart/mcp-cli

## What was added

| file | purpose |
|---|---|
| `tiger/schema.sql` | `ohlcv_5m` hypertable (ts, symbol, OHLCV) + index |
| `tiger/build_load_sql.py` | stdlib-only builder: CSVs -> `tiger/load_ohlcv.sql` (batched INSERTs, idempotent) |
| `tiger/mcp-config.example.json` | manual MCP config (command `tiger`, args `mcp start`) |
| `tiger/example-questions.md` | questions to ask the agent to verify the integration |
| `MLH-SUBMISSION-TIGER.md` | draft fields for the MLH submission form |

The backtester itself (`backtest.py`, `strategy.py`) is unchanged — it still
replays the bundled CSVs offline. The Tiger service is a second home for the
same data, so an agent can answer questions about it in plain language.

## Setup (needs a Tiger Cloud account)

```bash
# 1. Install the Tiger CLI (Linux/macOS/WSL)
curl -fsSL https://cli.tigerdata.com | sh

# 2. Log in (opens the browser for OAuth; use --headless on a machine
#    without a browser) and pick/create a project
tiger auth login

# 3. Create a FREE service (shared CPU, time-series add-on) and make it
#    the default for the following commands
tiger service create --name nvda-tsla --cpu shared

# 4. Create the table, then load the data (21,031 bars)
tiger db query --file tiger/schema.sql
python3 tiger/build_load_sql.py
tiger db query --file tiger/load_ohlcv.sql

# 5. Sanity-check from the CLI
tiger db query --command "SELECT symbol, count(*), min(ts), max(ts) FROM ohlcv_5m GROUP BY symbol;"
```

### Direct load (no CLI login needed)

If `tiger auth login` (OAuth device flow) is unavailable, load with the
service connection string from the console instead — the credentials file
the console offers for download (`tiger-cloud-<service>-credentials.txt`)
holds it. Any Postgres client works, e.g. with `psql`:

```bash
psql "$SERVICE_URL" -f tiger/schema.sql -f tiger/load_ohlcv.sql
```

This is the path actually used on 6 Dec 2026 (OAuth device flow returned
"authorization service is unavailable"; direct TCP also needs the Muse
`other_tcp` permission set to Ask). Verified loaded: 21,031 rows
(11,392 NVDAX + 9,639 TSLAX), 20 Oct 2026 21:20 – 1 Dec 2026 03:55 UTC,
table confirmed as a TimescaleDB hypertable.

## Connect the agent

```bash
# Antigravity (the agent this repo was built with) is supported directly:
tiger mcp install antigravity

# Or Gemini CLI:
tiger mcp install gemini
```

Restart the agent afterwards. For clients `tiger mcp install` does not know,
use the manual config in `tiger/mcp-config.example.json`.

## Verify it works

Ask the agent, in plain language (see `tiger/example-questions.md`):

1. **"What tables do I have?"** — it should list `ohlcv_5m` and describe it.
2. **"Which day had the biggest NVDAX 5-minute volume, and what happened
   to the price that day?"** — the agent queries the table via MCP.
3. **"Evaluate the NVDAX support-bounce signals in this data"** — the agent
   reads the strategy from `strategy.py` and checks it against the stored
   bars.

## Submit (MLH)

The challenge asks for **a screenshot of the Tiger Cloud dashboard** as the
submission. Take it from https://console.tigerdata.com after the service is
up and the data is loaded, then submit via the MLH dashboard (the form
fields are drafted in `MLH-SUBMISSION-TIGER.md`). Event window ends
10 Dec 2026; no per-challenge deadline is published on the challenge page.
