# nvda-top-tsla-pullback

A two-leg intraday strategy for tokenized stocks (NVDAX + TSLAX, Raydium
pools on Solana): NVDA trades a **support bounce near the long mean**
("TOP"), TSLA trades a **pullback inside an uptrend** — both with
take-profit-only exits and **no stop loss**. Plus a standalone backtester
that replays it on real 5-minute pool data.

This is a research artifact, not a money machine. Over the full bundled
history (28 trading days) it **loses** money — read the results before
running it anywhere near real capital.

## Origin

The strategy was built for the make.fun stocks-race 24 h bounty
(2 Dec 2026, $100, free entry). The original "Support" bot finished the
live race **rank 3 of 6,820 at +$10.91 (+1.09%)** and won $7. This repo
ports its chosen successor variant — NVDA TOP (2%/≥3%/TP 3%) + TSLA
pullback TP 2.5% without SL — from the TypeScript competition bot
(`original/main.ts`) into clean standalone Python, with the backtest
harness and data so anyone can reproduce the numbers. No make.fun kit,
no credentials, no wallet, no API keys anywhere in this repo.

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
| **NVDAX** — support bounce | close within **2%** of the long mean (last 60 closes, ~5 h) **and** at least **3%** below the running high | take-profit **+3%** from entry close, or forced sell 16:00 EST |
| **TSLAX** — pullback | short mean (last 12 closes, ~1 h) **above** long mean (uptrend intact) **and** close pulled back **below** the short mean **and** close still within **1% above** the long mean | take-profit **+2.5%** from entry close, or forced sell 16:00 EST |

**No stop loss, no trailing stop.** A signal needs at least 24 closes of
history. If the tiny phase stalls past 12:00 UTC it is abandoned so the
big legs are not starved. Deterministic: decisions depend only on bar
closes, never on the clock or randomness.

## How to run

Python 3.10+, no third-party dependencies.

```bash
python3 backtest.py                       # full bundled range, 21 Oct – 30 Nov
python3 backtest.py --from 2026-11-20 --to 2026-11-30
python3 backtest.py --tp-tsla 1.03        # parent variant: TSLA TP 3%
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

Full bundled range, **28 windows, 21 Oct – 30 Nov 2026**:

| | PnL | mean/day | win rate | positive days | worst maxDD |
|---|---:|---:|---:|---:|---:|
| **total** | **−$74.21** | −$2.65 | 29.1% (30/103 rounds) | 14/28 | 9.82% |
| NVDA leg | −$74.16 | | | | |
| TSLA leg | −$0.04 | | | | |

The November subset the variant was picked on (6 windows, 20–30 Nov):
**+$38.93** (mean +$6.49/day, 34.8% win rate) — but that is one day:
**23 Nov +$102.64**, when NVDA spiked ~+17% while the leg was held. Without
it, November is −$63.71 and the full range is −$176.85. Worst day:
**20 Nov −$82.12** — both legs rode down to the forced 16:00 EST sell,
exactly what no-stop-loss means.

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
28-day backtest, has no stop loss (a bad day cost −$82.12, −8.2% of
capital), and its positive November result depends on a single spike day.
The "$10/day in December" line in the original notes rests on 3 days.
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
