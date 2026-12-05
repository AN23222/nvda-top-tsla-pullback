# Original competition bot (reference only)

`main.ts` is the bot as it was built for the make.fun stocks-race
24 h bounty (2 Dec 2026): a TypeScript bot for the `agent-fun/bars-replay/v1`
harness (`vendor/makefun-bars.ts`, the line protocol shim). It is kept here
so the Python port in `strategy.py` can be checked line by line against the
real thing.

**It does not run standalone.** It speaks the harness protocol over stdin /
stdout and needs the competition harness to feed it bars. Do not try to run
it directly — run `python3 backtest.py` instead, which implements the same
rules against the bundled data.

Notes on the file itself:

* The header comment is the build log: the rules, the backtest numbers
  quoted at build time (+$102.29 over 20 Nov–3 Dec, December +$41.73), and
  the honest caveats the author wrote before building it. Read it — it is
  part of the record.
* One stale comment: the design note still says NVDA buys "within 0.5% of
  the long mean AND at least 2% below the running high". The code implements
  **2% / 3%** (the December variant) and the code is what ran. `strategy.py`
  follows the code.
* The file is MIT-licensed (see the repo `LICENSE`); the `.makefun` anchor
  and any competition credentials were deliberately not copied.
