# Data

5-minute OHLCV bars for the Raydium pools behind the tokenized stocks
NVDAX (NVDA) and TSLAX (TSLA), fetched from GeckoTerminal on 2 Dec 2026.

| file | rows | span (UTC) |
|---|---|---|
| `nvdax_5m.csv` | 11,403 | 20 Oct 2026 21:20 – 1 Dec 2026 03:55 |
| `tslax_5m.csv` | 9,648 | 20 Oct 2026 21:20 – 1 Dec 2026 03:55 |

Columns: `timestamp` (bar **start**, epoch seconds), `open`, `high`, `low`,
`close`, `volume`. Prices are the pool prices in USDC. The two files do not
cover every 5-minute slot (the feed has gaps); the backtester forward-fills
missing bars at the last close and reports how many bars were real per
window.

## Provenance and limits

* Source: GeckoTerminal API, Raydium pools for NVDAX / TSLAX. Market data
  (OHLCV) is factual price history; it is bundled here so the backtest runs
  offline and reproduces exactly.
* **The feed ends 1 Dec 2026 03:55 UTC.** The last full 24 h window that fits
  starts 30 Nov 01:00 UTC. The 1–3 Dec numbers quoted in the original build
  notes came from the competition's grade-local run and are not in this data.
* To refresh: fetch 5-minute OHLCV for the same pools from GeckoTerminal
  and replace these files (same columns, same bar-start timestamps). The
  backtester will pick them up with no code change.

No API keys, no credentials, no private data in this directory — just
public price history.
