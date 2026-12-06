# nvda-top-tsla-pullback

A two-leg intraday strategy for tokenized stocks (NVDAX + TSLAX, Raydium
pools on Solana): NVDA trades a **support bounce near the long mean**
("TOP"), TSLA trades a **pullback inside an uptrend** — both with
take-profit exits and a **−5% stop loss**. Plus a standalone backtester
that replays it on real 5-minute pool data.

This is a research artifact, not a money machine. Over the full bundled
history (28 trading days) it **loses** money — read the results before
running it anywhere near real capital.

## Tiger Cloud integration (MLH challenge)

The same OHLCV data also lives in a Tiger Cloud (TimescaleDB) service so an
AI agent can query and analyse it in plain language via Tiger MCP — see
`tiger/README.md`. Setup: `tiger auth login`, `tiger service create --name
nvda-tsla --cpu shared` (free tier), `tiger db query --file tiger/schema.sql`,
`python3 tiger/build_load_sql.py`, `tiger db query --file tiger/load_ohlcv.sql`,
`tiger mcp install antigravity`. MLH submission draft:
`MLH-SUBMISSION-TIGER.md`.

## Origin

The strategy was built for the make.fun stocks-race 24 h bounty
(2 Dec 2026, $100, free entry). The original "Support" bot finished the
live race **rank 3 of 6,820 at +$10.91 (+1.09%)** and won $7. This repo
ports its chosen successor variant — NVDA TOP (2%/≥3%/TP 3%) + TSLA
pullback TP 2.5% — from the TypeScript competition bot
(`original/main.ts`) into clean standalone Python, with the backtest
harness and data so anyone can reproduce the numbers. The original had
no stop loss; a **−5% stop loss was added on 5 Dec 2026** after sweeping
1–10% (see Results). No make.fun kit, no credentials, no wallet, no API
keys anywhere in this repo.

## The rules, exactly

Starting capital $1,000. Long-only, one entry per symbol per day, at most
16 orders per 5-minute bar, max slippage 200 bps per order.

**Warm-up / tiny phase (every day, first):** 18 × $1.10 tiny round trips
(9 NVDAX + 9 TSLAX), bought first, then closed in full (sell half, then
sell the rest) before any big leg may enter. Only the two big legs are ever
held. The tinies cost ~$0.08/day in fees and contribute ~$0 of PnL.

**Big legs — $491 each** (9 × $1.10 + $491 ≈ $500 = the 50% position cap
per asset; $982 of the $1,000 deployed):

| leg | entry (5-min close, 09:05–19:00 UTC) | exit |
|---|---|---|
| **NVDAX** — support bounce | close within **2%** of the long mean (last 60 closes, ~5 h) **and** at least **3%** below the running high | take-profit **+3%** from entry close, **stop loss −5%** from entry close, or forced sell 16:00 EST |
| **TSLAX** — pullback | short mean (last 12 closes, ~1 h) **above** long mean (uptrend intact) **and** close pulled back **below** the short mean **and** close still within **1% above** the long mean | take-profit **+2.5%** from entry close, **stop loss −5%** from entry close, or forced sell 16:00 EST |

**Stop loss −5% from the entry close**, checked on the same 5-minute
close as the take-profit (a close at or below 95% of the entry close
sells the leg in full; the exit latches until flat, like the TP). Change
it with `--sl` (percent, e.g. `--sl 2`); `--sl 0` disables it. **No
trailing stop.** A signal needs at least 24 closes of history. If the
tiny phase stalls past 12:00 UTC it is abandoned so the big legs are not
starved. Deterministic: decisions depend only on bar closes, never on
the clock or randomness.

## How to run

Python 3.10+, no third-party dependencies.

```bash
python3 backtest.py                       # full bundled range, 21 Oct – 30 Nov (SL −5% default)
python3 backtest.py --from 2026-11-20 --to 2026-11-30
python3 backtest.py --tp-tsla 1.03        # parent variant: TSLA TP 3%
python3 backtest.py --sl 2                # stop loss −2% instead of the −5% default
python3 backtest.py --sl 0                # no stop loss (the original design)
python3 backtest.py --json results/out.json
```

`strategy.py` holds the rules (import it to use the strategy elsewhere);
`backtest.py` holds the harness (data loading, 24 h windows, fill model).

### Fill model

Orders decided on bar *k* fill at bar *k+1*'s open. Fee 10 bps,
slippage 5 bps, price impact against pool depth (NVDAX $1,018,658;
TSLAX $1,144,050), rejected when the price moves more than 200 bps from
the decide bar's close; 50% weight cap per asset; $1 minimum notional;
anything left at the end of the window is flattened at the last close.
These are the race's published fees
("10 bps fee + 5 bps slippage + price impact per fill").

## Results (reproduced — run it yourself)

Full bundled range, **28 windows, 21 Oct – 30 Nov 2026**, with the **−5%
stop loss** (the default; `--sl 0` reproduces the original no-SL numbers):

| | PnL | mean/day | win rate | positive days | worst maxDD |
|---|---:|---:|---:|---:|---:|
| **total** | **−$33.62** | −$1.20 | 29.1% (30/103 rounds) | 14/28 | 6.60% |
| NVDA leg | −$51.59 | | | | |
| TSLA leg | +$17.98 | | | | |

The November subset the variant was picked on (6 windows, 20–30 Nov):
**+$65.78** (mean +$10.96/day, 34.8% win rate) — but that is one day:
**23 Nov +$102.64**, when NVDA spiked ~+17% while the leg was held. Without
it, November is −$36.86 and the full range is −$136.26. Worst day:
**04 Nov −$61.47** (20 Nov is now −$55.27 — the stop cut both legs
before the forced 16:00 EST sell).

### Before / after the stop loss

| | no SL (original) | SL −5% (now) |
|---|---:|---:|
| full range total | −$74.21 | **−$33.62** |
| full mean/day | −$2.65 | −$1.20 |
| full win rate | 29.1% | 29.1% |
| full worst day | −$82.12 (20 Nov) | −$61.47 (04 Nov) |
| full worst maxDD | 9.82% | 6.60% |
| Nov 20–30 subset | +$38.93 | **+$65.78** |
| TSLA leg (full) | −$0.04 | +$17.98 |
| NVDA leg (full) | −$74.16 | −$51.59 |

The stop does **not** make the strategy profitable — the full range is
still −$33.62. It cuts the loss by $40.59, caps the worst day, and turns
the TSLA leg positive, while the NVDA leg still carries the loss.

Sweep (total PnL, full range): none −$74.21, −1% −$76.13, −2% −$39.00,
−3% −$55.80, **−5% −$33.62**, −8% −$65.24, −10% −$81.77. −5% was chosen
because it has the best total on the full range *and* the second-best on
the subset (+$65.78); −1% wins the subset (+$80.79) but is worse than
no-SL on the full range and craters the win rate to 20.4%, so it was
rejected as an overfit to the cherry-picked 6 days. Full sweep table and
per-window numbers: [`results/backtest_2026-12-05.md`](results/backtest_2026-12-05.md).

Per-window table: [`results/backtest_2026-12-05.md`](results/backtest_2026-12-05.md).

### About the original +$102.29 claim

The build notes on the original bot claim +$102.29 over 20 Nov–3 Dec
(14 days), December +$41.73. That includes **1–3 Dec from the
competition's grade-local run, which is not in the bundled data** (the
feed ends 1 Dec 03:55 UTC), so it cannot be reproduced here. The November
portion reproduced here is **+$38.93**, not the implied +$60.56 — a ~$22
gap the original run left no script for (most likely a different data
snapshot from the 4 Dec run). The numbers above are what this code
actually produces on the bundled data.

## Risk disclaimer

**Backtests are not promises.** This strategy lost money over the full
28-day backtest (−$33.62 with the −5% stop loss; −$74.21 without it),
its worst day cost −$61.47 (−6.1% of capital), and its positive November
result depends on a single spike day. The "$10/day in December" line in
the original notes rests on 3 days.
Tokenized-stock pools are thin, prices gap, and past pool behaviour does
not predict the next race window. Do not trade real money on this without
your own validation, and never with money you cannot afford to lose.

## Data

`data/` holds 5-minute OHLCV for the NVDAX / TSLAX Raydium pools from
GeckoTerminal, 20 Oct – 1 Dec 2026 (see `data/README.md`). Prices are
public market data; no credentials are involved. To refresh, replace the
CSVs with the same columns.

## License

MIT — see [LICENSE](LICENSE). The original bot in `original/` is MIT too.
