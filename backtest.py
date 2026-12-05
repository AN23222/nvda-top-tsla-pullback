"""Standalone backtester for the NVDA TOP + TSLA pullback strategy.

Usage:
    python3 backtest.py [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--json OUT]

No third-party dependencies (stdlib only). No network: it reads the bundled
5-minute pool bars in ``data/``.

Market model (follows the race's published fees and the research backtester
``bt.py``/``bt5m.py`` — same model that produced the original research):
  * Orders decided on bar k fill at bar k+1's open.
  * Buy:  fee 10 bps, spend = notional * (1 - fee),
    price = open * (1 + 5 bps) * (1 + spend / depth), qty = spend / price.
  * Sell: value = qty * open,
    price = open * (1 - 5 bps) / (1 + value / depth),
    proceeds = qty * price * (1 - 10 bps).
  * A fill is rejected when the price moves more than MAX_SLIPPAGE_BPS
    (200 bps, from ``main.ts``) from the decide bar's close.
  * Position cap 50% of equity per asset; minimum notional $1; at most
    16 orders per bar; any position left at the end of the window is
    flattened at the last close.
  * Pool depth (USDC, from the race RULES): NVDAX $1,018,658, TSLAX $1,144,050.

Windows: 24 h, 01:00 UTC -> 01:00 UTC (20:00 EST -> 20:00 EST), 288 bars of
5 minutes. A window is skipped when it contains a weekend or Thanksgiving
(26 Nov 2026); 26->27 Nov is a SHORT session. Bars missing from the pool
feed are forward-filled at the last close (the pools trade 24/7, but the
feed has gaps). History starts empty at each window — the real bot gets
warm-up bars from the harness, so early-window signals can differ slightly;
see README.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from strategy import (  # noqa: E402
    BIG_NOTIONAL, CLOSE_MS, ENTRY_MS, MAX_ORDERS_PER_BAR, MAX_SLIPPAGE_BPS,
    NVDA, SL, TSLA, Strategy, TP_NVDA, TP_TSLA,
)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
START_CASH = 1000.0
FEE = 0.0010        # 10 bps per fill
SLIP = 0.0005       # 5 bps
MAXSLIP = MAX_SLIPPAGE_BPS / 10_000  # 200 bps vs the decide bar's close
DEPTH = {NVDA: 1_018_658.0, TSLA: 1_144_050.0}
SYMS = (NVDA, TSLA)
BARS_PER_WINDOW = 288
BAR_SECONDS = 300
# Cutoff of the bundled data: the feed ends 1 Dec 2026 03:55 UTC, so the
# last window that fits entirely in the data starts 30 Nov 01:00 UTC.
DATA_CUTOFF = 1_796_097_600 + 300  # 1 Dec 2026 04:05 UTC


def load_csv(symbol: str) -> dict:
    """{bar_start_epoch_s: (open, close)} for one symbol."""
    path = os.path.join(DATA_DIR, f"{symbol.lower()}_5m.csv")
    out = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            out[int(row["timestamp"])] = (float(row["open"]), float(row["close"]))
    return out


DATA = {s: load_csv(s) for s in SYMS}


def build_window(start_utc: int) -> dict:
    """288 bars of 5 min from ``start_utc`` (01:00 UTC), forward-filled."""
    res = {}
    for s in SYMS:
        d = DATA[s]
        prev = None
        for t in sorted(d):
            if t + BAR_SECONDS <= start_utc:
                prev = d[t][1]
            else:
                break
        last_c = prev
        o, c, real = [], [], []
        for i in range(BARS_PER_WINDOW):
            close_t = start_utc + (i + 1) * BAR_SECONDS
            bar_start = close_t - BAR_SECONDS
            if bar_start in d:
                bo, bc = d[bar_start]
                o.append(bo)
                c.append(bc)
                real.append(True)
                last_c = bc
            else:
                o.append(last_c)
                c.append(last_c)
                real.append(False)
        res[s] = {"o": o, "c": c, "real": real}
    return res


def windows(start_day: datetime.date, end_day: datetime.date) -> list:
    """Valid 24 h windows (tag, start_epoch, window). Same skip rules as the
    research backtester: no weekend inside, no Thanksgiving (26 Nov)."""
    out = []
    d = start_day
    while d <= end_day:
        prev = d - datetime.timedelta(days=1)
        wd = prev.weekday()  # Mon=0 .. Sun=6
        tag = f"{prev.strftime('%d %b')}->{d.strftime('%d %b')}"
        dt = datetime.datetime(d.year, d.month, d.day, 1, 0, tzinfo=datetime.timezone.utc)
        start = int(dt.timestamp())
        if wd in (4, 5):  # prev Fri/Sat -> window contains a weekend
            d += datetime.timedelta(days=1)
            continue
        if prev == datetime.date(2026, 11, 25):
            d += datetime.timedelta(days=1)
            continue  # contains Thanksgiving 26 Nov
        if prev == datetime.date(2026, 11, 26):
            tag += " SHORT"
        if start + BARS_PER_WINDOW * BAR_SECONDS > DATA_CUTOFF:
            break
        w = build_window(start)
        if any(w[s]["c"][0] is None for s in SYMS):
            d += datetime.timedelta(days=1)
            continue
        out.append((tag, start, w))
        d += datetime.timedelta(days=1)
    return out


def run_window(w: dict, start_utc: int, tp_nvda: float = TP_NVDA,
               tp_tsla: float = TP_TSLA, max_slip_bps: int = MAX_SLIPPAGE_BPS,
               sl: float | None = SL) -> dict:
    """Replay one 24 h window. Returns PnL, trades, rounds, wins, maxDD and
    per-leg PnL. Orders decided on bar i fill at bar i+1's open."""
    maxslip = max_slip_bps / 10_000
    cash = START_CASH
    pos: dict = {}  # sym -> [qty, cost]
    peak = START_CASH
    maxdd = 0.0
    trades = 0
    wins = 0
    rounds = 0
    leg_pnl = {s: 0.0 for s in SYMS}
    leg_trades = {s: 0 for s in SYMS}
    trade_log = []  # every fill, for auditability
    strat = Strategy(cash, tp_nvda=tp_nvda, tp_tsla=tp_tsla, sl=sl)
    pending = []  # (order, decide_close, decide_eq, decide_i)

    def execute(pending_orders, bar_i):
        """Execute orders decided on bar i-1 at bar i's open. Returns fills."""
        nonlocal cash, trades, wins, rounds
        fills = []
        for od, cl, eq in pending_orders:
            s = od["symbol"]
            op = w[s]["o"][bar_i]
            d = DEPTH[s]
            if od["side"] == "buy":
                notion = od["notional"]
                held_val = pos[s][0] * cl if s in pos else 0.0
                room = 0.5 * eq - held_val
                notion = min(notion, cash, room)
                if notion < 1.0:
                    fills.append({"status": "rejected", "symbol": s,
                                  "client_id": od.get("client_id", "")})
                    continue
                spend = notion * (1 - FEE)
                price = op * (1 + SLIP) * (1 + spend / d)
                if price > cl * (1 + maxslip):
                    fills.append({"status": "rejected", "symbol": s,
                                  "client_id": od.get("client_id", "")})
                    continue
                qty = spend / price
                if qty <= 0:
                    fills.append({"status": "rejected", "symbol": s,
                                  "client_id": od.get("client_id", "")})
                    continue
                cash -= notion
                q0, c0 = pos.get(s, (0.0, 0.0))
                pos[s] = [q0 + qty, c0 + notion]
                trades += 1
                leg_trades[s] += 1
                trade_log.append({"bar": bar_i, "symbol": s, "side": "buy",
                                  "qty": qty, "price": price,
                                  "notional": notion})
                fills.append({"status": "filled", "symbol": s,
                              "client_id": od.get("client_id", "")})
            else:
                if s not in pos:
                    continue
                qty = min(od.get("qty", pos[s][0]), pos[s][0])
                if qty <= 0:
                    continue
                if qty < pos[s][0] and qty * cl < 1.0:
                    continue
                value = qty * op
                price = op * (1 - SLIP) / (1 + value / d)
                if price < cl * (1 - maxslip):
                    fills.append({"status": "rejected", "symbol": s,
                                  "client_id": od.get("client_id", "")})
                    continue
                gross = qty * price
                proceeds = gross * (1 - FEE)
                cost0 = pos[s][1]
                pnl = proceeds - cost0 * (qty / pos[s][0])
                if qty == pos[s][0]:
                    rounds += 1
                    if pnl > 0:
                        wins += 1
                leg_pnl[s] += pnl
                cash += proceeds
                nq = pos[s][0] - qty
                nc = cost0 * (nq / pos[s][0]) if pos[s][0] > 0 else 0.0
                if nq <= 1e-12:
                    del pos[s]
                else:
                    pos[s] = [nq, nc]
                trades += 1
                leg_trades[s] += 1
                trade_log.append({"bar": bar_i, "symbol": s, "side": "sell",
                                  "qty": qty, "price": price,
                                  "proceeds": proceeds, "pnl": pnl})
                fills.append({"status": "filled", "symbol": s,
                              "client_id": od.get("client_id", "")})
        return fills

    for i in range(BARS_PER_WINDOW):
        eq = cash + sum(pos[s][0] * w[s]["c"][i] for s in pos)
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak if peak > 0 else 0
        maxdd = max(maxdd, dd)
        fills = execute(pending, i)
        pending = []
        if i >= BARS_PER_WINDOW - 1:
            break
        t_ms = (start_utc + (i + 1) * BAR_SECONDS) * 1000
        strat.cash = cash
        orders = strat.decide(
            t_ms,
            {s: w[s]["c"][i] for s in SYMS},
            fills,
            {s: tuple(v) for s, v in pos.items()},
        )
        eq_now = cash + sum(pos[s][0] * w[s]["c"][i] for s in pos)
        pending = [(o, w[o["symbol"]]["c"][i], eq_now) for o in orders[:MAX_ORDERS_PER_BAR]]

    # Flatten whatever is left at the last close.
    for s in list(pos):
        qty, cost0 = pos[s]
        op = w[s]["c"][BARS_PER_WINDOW - 1]
        d = DEPTH[s]
        price = op * (1 - SLIP) / (1 + qty * op / d)
        proceeds = qty * price * (1 - FEE)
        pnl = proceeds - cost0
        rounds += 1
        if pnl > 0:
            wins += 1
        leg_pnl[s] += pnl
        cash += proceeds
        trades += 1
        leg_trades[s] += 1
        trade_log.append({"bar": BARS_PER_WINDOW - 1, "symbol": s,
                          "side": "flatten", "qty": qty, "price": price,
                          "proceeds": proceeds, "pnl": pnl})
        del pos[s]
    eq = cash
    if eq > peak:
        peak = eq
    maxdd = max(maxdd, (peak - eq) / peak if peak > 0 else 0)
    return {"pnl": cash - START_CASH, "trades": trades, "rounds": rounds,
            "win": wins, "maxdd": maxdd, "leg_pnl": leg_pnl,
            "leg_trades": leg_trades, "trade_log": trade_log,
            "nreal": {s: sum(w[s]["real"]) for s in SYMS}}


def main() -> int:
    ap = argparse.ArgumentParser(description="Backtest NVDA TOP + TSLA pullback.")
    ap.add_argument("--from", dest="from_", default="2026-10-21",
                    help="first window start date YYYY-MM-DD (default 2026-10-21)")
    ap.add_argument("--to", dest="to", default="2026-11-30",
                    help="last window start date YYYY-MM-DD (default 2026-11-30)")
    ap.add_argument("--json", default=None, help="write per-window results as JSON")
    ap.add_argument("--tp-nvda", type=float, default=TP_NVDA,
                    help="NVDA take-profit, e.g. 1.03 (default: %(default)s)")
    ap.add_argument("--tp-tsla", type=float, default=TP_TSLA,
                    help="TSLA take-profit, e.g. 1.025 (default: %(default)s)")
    ap.add_argument("--max-slip-bps", type=int, default=MAX_SLIPPAGE_BPS,
                    help="max slippage in bps (default: %(default)s)")
    ap.add_argument("--sl", type=float, default=None,
                    help="stop loss in percent from entry close, e.g. 5 = -5%% "
                         "(default: no stop loss unless strategy.SL is set)")
    args = ap.parse_args()
    sl_mult = None
    if args.sl is not None and args.sl > 0:
        sl_mult = 1 - args.sl / 100
    elif args.sl is None:
        sl_mult = SL
    start_day = datetime.date.fromisoformat(args.from_)
    end_day = datetime.date.fromisoformat(args.to)
    ws = windows(start_day, end_day)
    rows = []
    sl_txt = "none" if sl_mult is None else f"-{(1 - sl_mult) * 100:.0f}%"
    print(f"windows: {len(ws)}  (start ${START_CASH:,.0f}, fee {FEE*10000:.0f} bps, "
          f"slip {SLIP*10000:.0f} bps, max slip {MAX_SLIPPAGE_BPS} bps, SL {sl_txt})")
    print(f"{'window':<18} {'PnL':>9} {'trades':>7} {'rounds':>7} "
          f"{'win':>5} {'maxDD':>7} {'NVDA':>9} {'TSLA':>9}")
    tot = 0.0
    tot_trades = tot_rounds = tot_wins = 0
    worst_dd = 0.0
    for tag, start, w in ws:
        r = run_window(w, start, tp_nvda=args.tp_nvda, tp_tsla=args.tp_tsla,
                         max_slip_bps=args.max_slip_bps, sl=sl_mult)
        rows.append({"window": tag, **r})
        tot += r["pnl"]
        tot_trades += r["trades"]
        tot_rounds += r["rounds"]
        tot_wins += r["win"]
        worst_dd = max(worst_dd, r["maxdd"])
        print(f"{tag:<18} {r['pnl']:+9.2f} {r['trades']:>7} {r['rounds']:>7} "
              f"{r['win']:>5} {r['maxdd']*100:>6.2f}% "
              f"{r['leg_pnl'][NVDA]:>+9.2f} {r['leg_pnl'][TSLA]:>+9.2f}")
    print(f"{'TOTAL':<18} {tot:+9.2f} {tot_trades:>7} {tot_rounds:>7} "
          f"{tot_wins:>5} {worst_dd*100:>6.2f}%")
    if rows:
        print(f"mean/day: {tot/len(rows):+.2f}  win rate: "
              f"{100*tot_wins/tot_rounds:.1f}% ({tot_wins}/{tot_rounds} rounds)  "
              f"positive days: {sum(1 for r in rows if r['pnl'] > 0)}/{len(rows)}")
    if args.json:
        with open(args.json, "w") as f:
            json.dump({"windows": rows, "total_pnl": tot, "trades": tot_trades,
                       "rounds": tot_rounds, "wins": tot_wins,
                       "worst_maxdd": worst_dd}, f, indent=2)
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
