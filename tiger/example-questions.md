# Example questions for the agent (via Tiger MCP)

Ask these in plain language after `tiger mcp install` — the agent should
answer from the `ohlcv_5m` table in Tiger Cloud, no SQL needed from you.
(The docs note the agent may take a while: it can make many MCP calls.)

## 1. Discovery (the quickstart's own check)

- "What tables do I have?"
- "Describe the ohlcv_5m table — what columns, how many rows, what date range?"

Expected: one table, `ohlcv_5m`, 21,031 rows (11,392 NVDAX + 9,639 TSLAX),
20 Oct 2026 21:20 – 1 Dec 2026 03:55 UTC.

## 2. Analysis

- "Which day had the biggest NVDAX 5-minute volume, and what happened to the price that day?"
- "On 23 Nov 2026, what did NVDAX and TSLAX do? Was there a spike?"
- "Compare NVDAX and TSLAX closes over the last week of November — which fell harder?"
- "How many 5-minute bars are there per day on average, and are there gaps?"

## 3. Strategy check (reads strategy.py + the stored bars)

- "Evaluate the NVDAX support-bounce signals in this data: a buy when the
  5-min close is within 2% of the 60-close mean and at least 3% below the
  running high, take-profit +3%. How often did the signal fire in November?"
- "Check the TSLAX pullback rule: short mean (12 closes) above long mean,
  close pulled back below the short mean but within 1% above the long mean.
  Did it fire on 23 Nov?"
