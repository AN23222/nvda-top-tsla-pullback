# MLH submission — Tiger Cloud challenge (DRAFT, fill in after the service is live)
Challenge: https://www.mlh.com/events/global-hack-week-open-source-week-1e/challenges/01a2416b-8e2c-a4d3-9905-2989569ea7db ("Integrate Tiger Cloud with your AI Agent with the Tiger CLI and MCP")
Project URL: https://github.com/AN23222/nvda-top-tsla-pullback
Local repo: ~/workspace/makefun/mlh-nvda-top-tsla-pullback/
Setup guide: tiger/README.md

## Project URL (paste into the form)
https://github.com/AN23222/nvda-top-tsla-pullback

## Technologies Used
Python, PostgreSQL, TimescaleDB, Tiger Cloud, Tiger CLI, Tiger MCP, Antigravity, Gemini CLI, GeckoTerminal, Solana, Raydium

## Description (paste into the form, markdown)

# nvda-top-tsla-pullback + Tiger Cloud

A two-leg intraday trading strategy for tokenized stocks (NVDAX + TSLAX,
Raydium pools on Solana), now wired to Tiger Cloud so an AI agent can query
and analyse the same market data in plain language.

## The integration

- **Data:** 21,031 five-minute OHLCV bars (11,392 NVDAX + 9,639 TSLAX,
  20 Oct – 1 Dec 2026 UTC, GeckoTerminal) loaded from the bundled CSVs into
  a Tiger Cloud TimescaleDB service as the `ohlcv_5m` hypertable
  (`tiger/schema.sql`, loader `tiger/build_load_sql.py` — stdlib-only,
  idempotent, batched INSERTs via `tiger db query --file`).
- **Agent:** Tiger MCP installed for Antigravity (`tiger mcp install
  antigravity`; manual config in `tiger/mcp-config.example.json`). The agent
  lists tables, describes the schema, and answers analysis questions without
  SQL — e.g. "Which day had the biggest NVDAX 5-minute volume?" and
  "Evaluate the NVDAX support-bounce signals in this data" (see
  `tiger/example-questions.md`).
- **CLI:** service created and managed with the Tiger CLI
  (`tiger service create --name nvda-tsla --cpu shared`, free tier).

## The strategy (unchanged)

- **NVDAX — support bounce ("TOP"):** buy when a 5-min close sits within 2%
  of the long mean (60 closes) AND at least 3% below the running high.
  Take-profit +3%.
- **TSLAX — pullback:** buy when the short mean (12 closes) is above the
  long mean (uptrend intact) AND the close has pulled back below the short
  mean but is still within 1% above the long mean. Take-profit +2.5%.
- **Risk:** -5% stop loss on both legs, forced sell 16:00 EST, long-only,
  one entry per symbol per day, $1,000 starting capital.

## Results (honest)

Backtested on 28 trading days of real pool data (21 Oct – 30 Nov 2026).
Full range: **-$33.62** with the -5% stop (vs -$74.21 without it). The
November subset was +$65.78, but that rests on a single spike day
(23 Nov, +$102.64). This is a research artifact, not a money machine.

## Run it

`python3 backtest.py` — full range, offline, no keys. Tiger setup:
`tiger/README.md`.

## Screenshot
- The challenge asks for a screenshot of the Tiger Cloud dashboard.
  Take it from https://console.tigerdata.com once the service is live and
  the data is loaded (file: tiger-dashboard-screenshot.png in the repo).

## Notes
- The exact MLH form fields are only visible after signing in to MLH.
  This file drafts the fields from the challenge text + yesterday's
  check-in form (project URL, technologies, description, screenshot).
- Event window ends 10 Dec 2026; no per-challenge deadline is published.
