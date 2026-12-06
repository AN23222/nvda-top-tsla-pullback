-- Tiger Cloud (TimescaleDB) schema for the NVDAX / TSLAX 5-minute OHLCV data
-- bundled in data/ (GeckoTerminal, Raydium pools, 20 Oct - 1 Dec 2026 UTC).
--
-- Run:  tiger db query --file tiger/schema.sql
-- Then: tiger db query --file tiger/load_ohlcv.sql   (generated, see build_load_sql.py)

CREATE TABLE IF NOT EXISTS ohlcv_5m (
  ts     TIMESTAMPTZ      NOT NULL,
  symbol TEXT             NOT NULL,
  open   DOUBLE PRECISION NOT NULL,
  high   DOUBLE PRECISION NOT NULL,
  low    DOUBLE PRECISION NOT NULL,
  close  DOUBLE PRECISION NOT NULL,
  volume DOUBLE PRECISION NOT NULL,
  PRIMARY KEY (ts, symbol)
);

-- Time-series table: chunked by time so range scans (the backtester's
-- rolling means, the agent's "what happened on 23 Nov?" questions) stay fast.
SELECT create_hypertable('ohlcv_5m', 'ts', if_not_exists => TRUE);

CREATE INDEX IF NOT EXISTS ohlcv_5m_symbol_ts_idx
  ON ohlcv_5m (symbol, ts DESC);
