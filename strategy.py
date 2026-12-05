"""NVDA TOP + TSLA pullback — faithful Python port of the competition bot.

Original: ``original/main.ts`` (TypeScript, make.fun bars-replay/v1 bot).
This module contains ONLY the strategy rules — no exchange, no network, no
make.fun harness. It decides orders bar by bar; :mod:`backtest` supplies the
bars and executes the fills.

Rules (December variant, verbatim from the original — the design comment in
``main.ts`` still says 0.5%/2% for NVDA, but the code implements 2%/3% and
the code is what ran, so the code governs):

* Universe: NVDAX and TSLAX (tokenized NVDA / TSLA, Raydium pools), 5-min bars.
* Tiny phase first: 18 x $1.10 tiny round trips (9 NVDAX + 9 TSLAX), bought
  first, then closed in full (sell half, then sell the rest) before any big
  leg may enter. Only the two big legs are ever held.
* Big legs: ~$491 each (9 x $1.10 + $491 ~= $500 = the 50% position cap per
  asset; $982 deployed of the $1,000). One entry per symbol per day.
    - NVDAX (support-bounce, "TOP"): buy when a 5-minute close sits within
      2% of the long mean AND at least 3% below the running high.
    - TSLAX (pullback): buy when the short mean is above the long mean
      (uptrend intact) AND the close has pulled back below the short mean
      AND the close is still within 1% above the long mean.
* Exits: take-profit — NVDA +3%, TSLA +2.5% from the entry close — plus a
  stop loss of **-5%** (sell when a close falls to or below 95% of the entry
  close, same bar/close check as the take-profit) and the forced sell at
  16:00 EST. No trailing stop.
* Entry window: 09:05–19:00 UTC for big legs (09:05 UTC = 04:05 EST);
  tiny phase abandoned at 12:00 UTC if stalled.
* Max slippage 200 bps on every order. Long-only. At most 16 orders/bar.

Long mean = mean of the last 60 five-minute closes (~5h); short mean = last
12 (~1h). A signal needs at least 24 closes of history. Deterministic:
decisions depend only on bar closes, never on the clock or randomness.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DAY_MS = 86_400_000
FIVE_MIN_MS = 300_000
# 09:05 UTC = 04:05 EST: first 5-minute close after the pre-market open.
ENTRY_MS = 9 * 3_600_000 + 5 * 60_000
# 21:05 UTC = 16:05 EST: first 5-minute close after the 16:00 EST close.
CLOSE_MS = 21 * 3_600_000 + 5 * 60_000
# 19:00 UTC = 14:00 EST: last 5-minute close a big leg may enter on.
BIG_DEADLINE_MS = 19 * 3_600_000
# 12:00 UTC = 07:00 EST: if the tiny phase is not done by now (missing bars
# stalling a step), abandon it so the big phase is not starved.
TINY_DEADLINE_MS = 12 * 3_600_000
# Tiny buy: $1.10 (min buy is $1).
TINY_NOTIONAL = 1.10
# Tiny buys per symbol (9 NVDAX + 9 TSLAX = 18).
TINIES_PER_SYMBOL = 9
# Big buy: $491.
BIG_NOTIONAL = 491.0
# Max slippage on every order.
MAX_SLIPPAGE_BPS = 200
# Take profit NVDA: sell when a close is at least 3% above the entry close.
TP_NVDA = 1.03
# Take profit TSLA: sell when a close is at least 2.5% above the entry close.
TP_TSLA = 1.025
# Stop loss (multiplier of the entry close): sell when a close falls to or
# below entry * SL. Chosen by the SL sweep on 5 Dec 2026 (see README):
# -5% beat no-SL and every other level on total PnL over the full 28-day
# range (-$33.62 vs -$74.21) and the Nov 20-30 subset (+$65.78 vs +$38.93),
# while cutting the worst day from -$82.12 to -$61.47. None = no stop loss.
SL: float | None = 0.95
# Long mean: last 60 five-minute closes (~5h); short mean: last 12 (~1h).
LONG_WIN = 60
SHORT_WIN = 12
# A signal needs at least 24 five-minute closes of history.
MIN_HIST = 24
# At most 16 orders per bar (harness cap).
MAX_ORDERS_PER_BAR = 16

NVDA = "NVDAX"
TSLA = "TSLAX"
SYMBOLS = (NVDA, TSLA)


@dataclass
class Leg:
    """Per-symbol state for the big leg (mirrors the TypeScript ``Leg``)."""

    closes: list = field(default_factory=list)  # 5-min closes, oldest first, cap LONG_WIN
    prev_close: float = 0.0
    run_high: float = 0.0  # highest 5-min close seen so far
    big_sent: bool = False  # a big buy was sent and not yet confirmed filled/rejected
    big_attempt_id: str = ""
    big_attempts: int = 0
    big_entry_close: float = 0.0  # entry close of the big position (TP measured from it)
    big_active: bool = False  # the big position is confirmed held
    exit_latched: bool = False  # TP or the 16:00 exit latched; keep selling until flat


def _note_close(leg: Leg, close: float) -> None:
    if leg.closes:
        leg.prev_close = leg.closes[-1]
    leg.closes.append(close)
    if len(leg.closes) > LONG_WIN:
        leg.closes.pop(0)
    if close > leg.run_high:
        leg.run_high = close


def _mean_of(closes: list, n: int) -> float:
    take = min(n, len(closes))
    if take == 0:
        return 0.0
    return sum(closes[len(closes) - take:]) / take


def _near_ma(close: float, ma: float) -> bool:
    """|close - ma| <= 2% of ma (December variant; original was 0.5%)."""
    if ma == 0:
        return False
    return abs(close - ma) <= 0.02 * ma


def _down_from_high(close: float, high: float) -> bool:
    """Close is at least 3% below high (December variant; original was 2%)."""
    if high == 0:
        return False
    return (high - close) >= 0.03 * high


class Strategy:
    """One trading day of the NVDA TOP + TSLA pullback strategy.

    ``decide`` is called once per 5-minute bar with that bar's closes and the
    fills that arrived on it; it returns the orders decided on that bar (to be
    executed at the NEXT bar's open, like the real harness).
    """

    def __init__(self, cash: float, tp_nvda: float = TP_NVDA,
                 tp_tsla: float = TP_TSLA, sl: float | None = SL):
        self.cash = cash
        self.tp_nvda = tp_nvda
        self.tp_tsla = tp_tsla
        self.sl = sl
        self.legs = {s: Leg() for s in SYMBOLS}
        # Tiny phase: 0 = buy NVDA tinies, 1 = buy TSLA tinies,
        # 2 = sell halves, 3 = sell rests, 4 = done.
        self.tiny_step = 0
        self.tiny_done = False

    def decide(self, t_ms: int, closes: dict, fills: list, positions: dict) -> list:
        """Decide orders for one 5-minute bar.

        ``t_ms``: bar close time (epoch ms). ``closes``: {symbol: close}.
        ``fills``: fills that arrived on this bar (dicts with ``status``,
        ``symbol`` and ``client_id``). ``positions``: {symbol: (qty, cost)}.
        Returns a list of order dicts: ``{"side", "symbol", "notional"}`` for
        buys, ``{"side", "symbol", "qty"}`` for sells.
        """
        orders: list = []

        def push(order: dict) -> None:
            if len(orders) < MAX_ORDERS_PER_BAR:
                orders.append(order)

        # Decisions only on 5-minute closes.
        if t_ms % FIVE_MIN_MS != 0:
            return []
        ms = t_ms % DAY_MS
        closed_now = set()
        for symbol, close in closes.items():
            leg = self.legs.get(symbol)
            if leg is None:
                continue
            _note_close(leg, close)
            closed_now.add(symbol)
        if not closed_now:
            return []

        # A rejected big buy frees its leg to try again on the next signal bar.
        for fill in fills:
            if fill.get("status") != "rejected":
                continue
            for symbol, leg in self.legs.items():
                if fill.get("symbol") == symbol and fill.get("client_id") == leg.big_attempt_id:
                    leg.big_sent = False
                    leg.big_attempt_id = ""

        was_tiny_done = self.tiny_done
        # Tiny phase: 18 x $1.10, then close them in full before any big leg.
        if not self.tiny_done and ms >= ENTRY_MS:
            if ms >= TINY_DEADLINE_MS:
                self.tiny_step = 4
                self.tiny_done = True
            elif self.tiny_step == 0 and NVDA in closed_now:
                for _ in range(TINIES_PER_SYMBOL):
                    push({"side": "buy", "symbol": NVDA, "notional": TINY_NOTIONAL,
                          "max_slippage_bps": MAX_SLIPPAGE_BPS})
                self.tiny_step = 1
            elif self.tiny_step == 1 and TSLA in closed_now:
                for _ in range(TINIES_PER_SYMBOL):
                    push({"side": "buy", "symbol": TSLA, "notional": TINY_NOTIONAL,
                          "max_slippage_bps": MAX_SLIPPAGE_BPS})
                self.tiny_step = 2
            elif self.tiny_step == 2:
                for symbol in SYMBOLS:
                    pos = positions.get(symbol)
                    if pos is None or pos[0] <= 0:
                        continue
                    qty = pos[0] / 2
                    if qty > 0:
                        push({"side": "sell", "symbol": symbol, "qty": qty,
                              "max_slippage_bps": MAX_SLIPPAGE_BPS})
                self.tiny_step = 3
            elif self.tiny_step == 3:
                for symbol in SYMBOLS:
                    pos = positions.get(symbol)
                    if pos is None or pos[0] <= 0:
                        continue
                    push({"side": "sell", "symbol": symbol, "qty": pos[0],
                          "max_slippage_bps": MAX_SLIPPAGE_BPS})
                self.tiny_step = 4
                self.tiny_done = True

        # Big legs: exit a held leg, or enter on its signal (only once the
        # tiny phase finished in an earlier batch, so positions never mix).
        for symbol in SYMBOLS:
            if symbol not in closed_now:
                continue
            leg = self.legs[symbol]
            pos = positions.get(symbol)
            holding = pos is not None and pos[0] > 0
            if leg.big_sent and holding:
                leg.big_active = True
            if not holding:
                leg.big_active = False
                if leg.exit_latched:
                    leg.exit_latched = False
            close = leg.closes[-1]
            if holding and not leg.big_active and not leg.big_sent:
                # Stray position: a tiny leftover whose close was rejected.
                # Sell it in full now so the leg is flat and can still enter.
                push({"side": "sell", "symbol": symbol, "qty": pos[0],
                      "max_slippage_bps": MAX_SLIPPAGE_BPS})
                continue
            if holding and leg.big_active:
                if not leg.exit_latched:
                    tp = self.tp_nvda if symbol == NVDA else self.tp_tsla
                    if close >= leg.big_entry_close * tp:
                        leg.exit_latched = True
                    elif (self.sl is not None
                            and close <= leg.big_entry_close * self.sl):
                        leg.exit_latched = True
                    elif ms >= CLOSE_MS:
                        leg.exit_latched = True
                if leg.exit_latched:
                    push({"side": "sell", "symbol": symbol, "qty": pos[0],
                          "max_slippage_bps": MAX_SLIPPAGE_BPS})
            elif (not holding and not leg.big_sent and was_tiny_done
                    and ENTRY_MS <= ms < BIG_DEADLINE_MS):
                long_ma = _mean_of(leg.closes, LONG_WIN)
                short_ma = _mean_of(leg.closes, SHORT_WIN)
                if len(leg.closes) < MIN_HIST or long_ma == 0 or short_ma == 0:
                    continue
                if symbol == NVDA:
                    fire = _near_ma(close, long_ma) and _down_from_high(close, leg.run_high)
                else:
                    fire = (short_ma > long_ma and close < short_ma
                            and close >= 0.99 * long_ma)
                if fire and self.cash >= BIG_NOTIONAL:
                    leg.big_attempts += 1
                    leg.big_attempt_id = f"big-{symbol.lower()}-{leg.big_attempts}"
                    leg.big_sent = True
                    leg.big_entry_close = close
                    push({"side": "buy", "symbol": symbol, "notional": BIG_NOTIONAL,
                          "max_slippage_bps": MAX_SLIPPAGE_BPS,
                          "client_id": leg.big_attempt_id})
        return orders
