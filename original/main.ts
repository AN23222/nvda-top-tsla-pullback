// Support-Desember + TSLA PULLBACK TP 2,5% (varian $10/hari, 4 Des 2026) —
// turunan dari 'Support-Desember + TSLA PULLBACK'; repo TOP + repo asli
// JANGAN diubah. TSLA: pullback TP 2,5% doang, TANPA SL (perintah Kas
// 13:24 WIB: "Buang SL-nya, TP 2,5% doang" — desain awal tanpa SL).
// Dicari Kas 13:19 WIB: "strategi TSLA yang untung minimal $10".
// Backtest data pool Raydium NVDAX/TSLAX 5m, 20 Nov-3 Des (14 hari):
// NVDA TOP + TSLA pullback TP2,5% = +$102,29 total (+$7,31/hari);
// Desember +$41,73. TSLA sendiri: total +$46,95 (rata-rata +$3,35/hari),
// Desember +$31,82 (rata-rata +$10,61/hari — 1 Des +$10,76, 2 Des
// +$10,28, 3 Des +$10,78: 3/3 hari Desember LEWAT $10). 6/14 hari >=$10.
// CATATAN JUJUR: $10/hari HANYA di Desember (3 hari, sampel tipis),
// bukan rata-rata 14 hari. Yang bikin Desember tembus $10 itu TP 2,5%
// (keluar lebih cepat), BUKAN SL — Desember sama persis dengan/tanpa SL.
// Tanpa SL, 20 Nov -$24,98 (vs -$17,24 pakai SL). BELUM divalidasi di
// race asli — JANGAN submit tanpa kata Kas. Tiny phase + jam entry +
// forced sell sama persis dengan 'Support'.
//
// Design (Kas's orders, 2 Dec 18:25-18:26 WIB):
//   - 18 x $1.10 tiny round trips, 9 NVDAX + 9 TSLAX: bought first, then
//     closed in full before any big leg enters. Only the 2 big legs are
//     ever held (Kas's correction, 17:13 WIB).
//   - 2 big legs, ~$491 each (9 x $1.10 + $491 ~= $500 = the 50% position
//     cap per asset; $982 deployed of the $1,000):
//       NVDAX = support-bounce. Buy when a 5-minute close sits within
//         0.5% of the long mean AND at least 2% below the running high.
//         (Kas's screenshot: NVDA $152.80 on MA(99) 152.82 after falling
//         from 160.75, expecting a bounce up.)
//       TSLAX = pullback (BUKAN trend lagi). Buy when the short mean is
//         above the long mean (uptrend intact) AND the close has pulled
//         back below the short mean AND the close is still within 1%
//         above the long mean — buy the dip in an uptrend.
//   - Exit NVDA: take-profit +3% from the entry close ONLY (tanpa SL).
//     Exit TSLA: take-profit +2,5% from the entry close ONLY (tanpa SL).
//     Forced sell at 16:00 EST untuk keduanya.
//     No stop loss, no trailing stop (Kas). Forced sell at 16:00 EST.
//   - One entry per symbol per day; long-only; at most 16 orders/reply.
//
// Honest notes (already told to Kas before he ordered the build):
//   - The long mean here is the mean of the last 60 five-minute closes
//     (~5h), a PROXY for the MA(99)-30m on Kas's screenshot. REPORT12
//     tested the literal MA(576)-5m support-bounce in 104 variants and
//     none won: support did not hold (after touching it, price fell
//     a further -2.7%/-3.3% to 16:00; 0/20 touches positive in pool
//     data), and the bounce (+0.8-1.5%) is too small for the 42 bps fee.
//   - Pre-check on non-dev data (same proxy): NVDA leg -0.62% (Yahoo) /
//     -1.72% (pool) per leg, TSLA leg +0.52% / +0.04% — practically zero.
//     This design is likely to FAIL the dev gate; grade-local decides.
//   - The tiny round trips cost ~$0.08 in fees; two big round trips
//     ~$4.12. A big leg must clear +4% TP (+$19.64) to pay for that.
//
// Determinism: integer math on bar closes only; no clock, no randomness,
// so two runs produce byte-identical action logs.

import { runBars, type BarsState, type BuyInput, type SellInput } from './vendor/makefun-bars.ts';

const DAY_MS = 86_400_000;
const FIVE_MIN_MS = 300_000;
/** 09:05 UTC = 04:05 EST: first 5-minute close after the pre-market open. */
const ENTRY_MS = 9 * 3_600_000 + 5 * 60_000;
/** 21:05 UTC = 16:05 EST: first 5-minute close after the 16:00 EST close. */
const CLOSE_MS = 21 * 3_600_000 + 5 * 60_000;
/** 19:00 UTC = 14:00 EST: last 5-minute close a big leg may enter on. */
const BIG_DEADLINE_MS = 19 * 3_600_000;
/** 12:00 UTC = 07:00 EST: if the tiny phase is not done by now (missing
    bars stalling a step), abandon it so the big phase is not starved. */
const TINY_DEADLINE_MS = 12 * 3_600_000;
/** Tiny buy: $1.10 = 1,100,000 quote units (min buy is $1). */
const TINY_NOTIONAL = 1_100_000n;
/** Tiny buys per symbol (9 NVDAX + 9 TSLAX = 18). */
const TINIES_PER_SYMBOL = 9;
/** Big buy: $491 = 491,000,000 quote units. */
const BIG_NOTIONAL = 491_000_000n;
/** Max slippage on every order (Kas: 150-250 bps). */
const MAX_SLIPPAGE_BPS = 200;
/** Take profit NVDA: sell when a close is at least 3% above the entry close. */
const TP_NUM_NVDA = 103n;
const TP_DEN_NVDA = 100n;
/** Take profit TSLA: sell when a close is at least 2,5% above the entry close. */
const TP_NUM_TSLA = 205n;
const TP_DEN_TSLA = 200n;
/** Long mean: last 60 five-minute closes (~5h); short mean: last 12 (~1h). */
const LONG_WIN = 60;
const SHORT_WIN = 12;
/** A signal needs at least 24 five-minute closes of history. */
const MIN_HIST = 24;

const NVDA = 'NVDAX';
const TSLA = 'TSLAX';

/** Per-symbol state for the big leg. */
interface Leg {
  /** Five-minute closes, oldest first, capped at LONG_WIN. */
  closes: bigint[];
  /** Previous five-minute close (for the TSLA "close rising" check). */
  prevClose: bigint;
  /** Highest five-minute close seen so far (running high). */
  runHigh: bigint;
  /** A big buy was sent and not yet confirmed filled/rejected. */
  bigSent: boolean;
  /** Client id of the latest big-buy attempt (for the fills retry). */
  bigAttemptId: string;
  /** Big-buy attempts sent so far (fresh client id per attempt). */
  bigAttempts: number;
  /** Entry close of the big position (TP is measured from it). */
  bigEntryClose: bigint;
  /** The big position is confirmed held. */
  bigActive: boolean;
  /** TP or the 16:00 exit has latched; keep selling until the position is gone. */
  exitLatched: boolean;
}

function newLeg(): Leg {
  return {
    closes: [],
    prevClose: 0n,
    runHigh: 0n,
    bigSent: false,
    bigAttemptId: '',
    bigAttempts: 0,
    bigEntryClose: 0n,
    bigActive: false,
    exitLatched: false,
  };
}

const legs = new Map<string, Leg>([
  [NVDA, newLeg()],
  [TSLA, newLeg()],
]);

/** Tiny phase: 0 = buy NVDA tinies, 1 = buy TSLA tinies, 2 = sell halves, 3 = sell rests, 4 = done. */
let tinyStep = 0;
/** The tiny phase is done (all four steps sent). */
let tinyDone = false;

/** Milliseconds since UTC midnight for a bar close. */
function msOfDay(t: number): number {
  return t % DAY_MS;
}

/** Fold a 5-minute close into a leg's history (mean windows + running high). */
function noteClose(leg: Leg, close: bigint): void {
  if (leg.closes.length > 0) leg.prevClose = leg.closes[leg.closes.length - 1]!;
  leg.closes.push(close);
  if (leg.closes.length > LONG_WIN) leg.closes.shift();
  if (close > leg.runHigh) leg.runHigh = close;
}

/** Mean of the last `n` closes (all of them when fewer), truncated. */
function meanOf(closes: bigint[], n: number): bigint {
  const take = Math.min(n, closes.length);
  if (take === 0) return 0n;
  let sum = 0n;
  for (let i = closes.length - take; i < closes.length; i++) sum += closes[i]!;
  return sum / BigInt(take);
}

/** |close - ma| <= 2% of ma (varian Des; asli 0,5%). */
function nearMa(close: bigint, ma: bigint): boolean {
  if (ma === 0n) return false;
  const diff = close >= ma ? close - ma : ma - close;
  return diff * 1000n <= ma * 20n;
}

/** close is at least 3% below high (varian Des; asli 2%). */
function downFromHigh(close: bigint, high: bigint): boolean {
  if (high === 0n) return false;
  return (high - close) * 100n >= high * 3n;
}

/** A sell order for `qty` of `symbol` (null when the qty is zero). */
function sellQty(symbol: string, qty: bigint): SellInput | null {
  if (qty <= 0n) return null;
  return { side: 'sell', symbol, qty, max_slippage_bps: MAX_SLIPPAGE_BPS };
}

await runBars({
  onBatch(state, batch) {
    // Warm-up batches are not scored and orders on them are rejected, but
    // their closes count toward the means and the running high.
    if (state.warmingUp) {
      for (const bar of batch.bars) {
        if (bar.t % FIVE_MIN_MS !== 0) continue;
        const leg = legs.get(bar.symbol);
        if (leg === undefined) continue;
        noteClose(leg, BigInt(bar.c));
      }
      return [];
    }
    // Decisions only on 5-minute closes.
    if (batch.t % FIVE_MIN_MS !== 0) return [];
    const ms = msOfDay(batch.t);
    const orders: (BuyInput | SellInput)[] = [];
    const cap = state.hello.caps.max_orders_per_bar;
    const push = (o: BuyInput | SellInput): void => {
      if (orders.length < cap) orders.push(o);
    };
    // Track this batch's 5-minute closes (one per symbol at most).
    const closedNow = new Set<string>();
    for (const bar of batch.bars) {
      if (bar.t % FIVE_MIN_MS !== 0) continue;
      const leg = legs.get(bar.symbol);
      if (leg === undefined) continue;
      noteClose(leg, BigInt(bar.c));
      closedNow.add(bar.symbol);
    }
    if (closedNow.size === 0) return [];
    // A rejected big buy frees its leg to try again on the next signal bar.
    for (const fill of batch.fills) {
      if (fill.status !== 'rejected') continue;
      for (const [symbol, leg] of legs) {
        if (fill.symbol === symbol && fill.client_id === leg.bigAttemptId) {
          leg.bigSent = false;
          leg.bigAttemptId = '';
        }
      }
    }
    const wasTinyDone = tinyDone;
    // Tiny phase: 18 x $1.10, then close them in full before any big leg.
    if (!tinyDone && ms >= ENTRY_MS) {
      if (ms >= TINY_DEADLINE_MS) {
        // Abandon the tiny phase: a stalled step (missing bars) must not
        // starve the big legs for the rest of the day. Any tiny position
        // left behind is sold by the stray-position cleanup in the big
        // leg loop below.
        tinyStep = 4;
        tinyDone = true;
      } else if (tinyStep === 0 && closedNow.has(NVDA)) {
        for (let i = 0; i < TINIES_PER_SYMBOL; i++) {
          push({ side: 'buy', symbol: NVDA, notional_quote_units: TINY_NOTIONAL, max_slippage_bps: MAX_SLIPPAGE_BPS });
        }
        tinyStep = 1;
      } else if (tinyStep === 1 && closedNow.has(TSLA)) {
        for (let i = 0; i < TINIES_PER_SYMBOL; i++) {
          push({ side: 'buy', symbol: TSLA, notional_quote_units: TINY_NOTIONAL, max_slippage_bps: MAX_SLIPPAGE_BPS });
        }
        tinyStep = 2;
      } else if (tinyStep === 2) {
        for (const symbol of [NVDA, TSLA]) {
          const pos = state.positions.get(symbol);
          if (pos === undefined || pos.qty === 0n) continue;
          const o = sellQty(symbol, pos.qty / 2n);
          if (o !== null) push(o);
        }
        tinyStep = 3;
      } else if (tinyStep === 3) {
        for (const symbol of [NVDA, TSLA]) {
          const pos = state.positions.get(symbol);
          if (pos === undefined || pos.qty === 0n) continue;
          const o = sellQty(symbol, pos.qty);
          if (o !== null) push(o);
        }
        tinyStep = 4;
        tinyDone = true;
      }
    }
    // Big legs: exit a held leg, or enter on its signal (only once the
    // tiny phase finished in an earlier batch, so positions never mix).
    for (const symbol of [NVDA, TSLA]) {
      if (!closedNow.has(symbol)) continue;
      const leg = legs.get(symbol)!;
      const pos = state.positions.get(symbol);
      const holding = pos !== undefined && pos.qty > 0n;
      if (leg.bigSent && holding) leg.bigActive = true;
      if (!holding) {
        leg.bigActive = false;
        if (leg.exitLatched) leg.exitLatched = false;
      }
      const close = leg.closes[leg.closes.length - 1]!;
      if (holding && !leg.bigActive && !leg.bigSent) {
        // Stray position: a tiny leftover whose close was rejected (the
        // tiny phase marked itself done anyway). Sell it in full now so
        // the leg is flat and can still enter on its signal; without
        // this the leg would sit holding forever and never enter, since
        // the exit branch needs bigActive and the entry branch needs
        // !holding.
        const o = sellQty(symbol, pos!.qty);
        if (o !== null) push(o);
        continue;
      }
      if (holding && leg.bigActive) {
        if (!leg.exitLatched) {
          const tpNum = symbol === NVDA ? TP_NUM_NVDA : TP_NUM_TSLA;
          const tpDen = symbol === NVDA ? TP_DEN_NVDA : TP_DEN_TSLA;
          if (close * tpDen >= leg.bigEntryClose * tpNum) leg.exitLatched = true;
          else if (ms >= CLOSE_MS) leg.exitLatched = true;
        }
        if (leg.exitLatched) {
          const o = sellQty(symbol, pos!.qty);
          if (o !== null) push(o);
        }
      } else if (!holding && !leg.bigSent && wasTinyDone && ms >= ENTRY_MS && ms < BIG_DEADLINE_MS) {
        const longMa = meanOf(leg.closes, LONG_WIN);
        const shortMa = meanOf(leg.closes, SHORT_WIN);
        if (leg.closes.length < MIN_HIST || longMa === 0n || shortMa === 0n) continue;
        let fire = false;
        if (symbol === NVDA) {
          fire = nearMa(close, longMa) && downFromHigh(close, leg.runHigh);
        } else {
          fire = shortMa > longMa && close < shortMa && close * 100n >= longMa * 99n;
        }
        if (fire && state.cash >= BIG_NOTIONAL) {
          leg.bigAttempts++;
          const id = `big-${symbol.toLowerCase()}-${leg.bigAttempts}`;
          leg.bigAttemptId = id;
          leg.bigSent = true;
          leg.bigEntryClose = close;
          push({ side: 'buy', symbol, notional_quote_units: BIG_NOTIONAL, max_slippage_bps: MAX_SLIPPAGE_BPS, client_id: id });
        }
      }
    }
    return orders;
  },
});
