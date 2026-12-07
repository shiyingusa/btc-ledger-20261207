"""BTC Ledger trading bot (make.fun btc-ledger/v1).

Reads one candle line per asset on stdin, answers each with exactly one
decision line on stdout. Fully deterministic: integer arithmetic only, no
randomness, no clock, no I/O besides stdin/stdout, nothing on stderr.

Strategy (see STRATEGY.md for the full description):
  - Per asset, a fast EMA (8 candles) over a slow EMA (32 candles) of the
    close, in pBTC. An entry needs the fast EMA ahead of the slow one by
    0.30%, holding for 4 consecutive candles, with the close at least 1%
    above the slow EMA, so range-bound chop does not trigger trades.
  - One position per asset, 33% of total holdings each: with three assets
    that puts almost the whole book to work when all three trend together.
  - Exits: sell the whole position when the fast EMA falls back below the
    slow one. No per-asset trailing stop: 15-minute noise in this market
    is larger than any useful trail, so tight trails only fire on noise.
  - Whole-book de-risk: the bot mirrors the engine's ledger internally
    (balance, positions, pending orders, fills at the next open, 0.3% fee)
    and tracks its own equity against the peak since it last went flat.
    If that drawdown passes 2.5%, it liquidates everything and pauses
    new buys for a while.
"""

import sys
import json

ASSETS = ("ETH", "SOL", "RAY")

# ---- strategy parameters (tuned on the practice window, checked on halves) ----
FAST_N = 8
SLOW_N = 32
ENTRY_THR = 30        # fast must exceed slow by 0.30% to enter (units of 1e-4)
EXIT_THR = 10         # fast below slow by 0.10% to exit (units of 1e-4)
CONFIRM = 4           # consecutive candles the entry signal must hold
PRICE_THR = 100       # close must beat the slow EMA by 1.00% (units of 1e-4)
BUY_PCT = 33          # percent of total holdings spent per entry
WARMUP = 48           # steps before the first trade is allowed
NO_BUY_AFTER = 272    # do not open new positions after this step index
COOLDOWN = 8          # steps after an exit before re-entering the same asset
EQ_DD_LIMIT = 250     # 2.50% own-equity drawdown (vs peak since last flat) -> liquidate
EQ_PAUSE = 24         # steps to pause buying after a whole-book liquidation

# ---- engine constants (RULES.txt) ----
START_PBTC = 10 ** 12
SCALE = 10 ** 12
FEE_NUM = 9970
FEE_DEN = 10000
EMA_SCALE = 10 ** 6
FAST_K_NUM = 2
FAST_K_DEN = FAST_N + 1
SLOW_K_NUM = 2
SLOW_K_DEN = SLOW_N + 1


def main():
    balance = START_PBTC
    positions = {a: 0 for a in ASSETS}       # qty in 10^-12 units
    latest_close = {a: 0 for a in ASSETS}    # pBTC per unit
    ema_fast = {a: 0 for a in ASSETS}        # close * EMA_SCALE
    ema_slow = {a: 0 for a in ASSETS}
    seen = {a: 0 for a in ASSETS}            # closes seen per asset
    pending = {}                             # asset -> ("buy", spend) | ("sell", qty)
    reserved = 0                             # spends of buys decided, not yet filled
    confirm = {a: 0 for a in ASSETS}         # consecutive entry-signal candles
    cooldown_until = {a: -1 for a in ASSETS}
    pause_until = -1
    liquidate = False                        # whole-book liquidation in progress

    step = -1
    cur_t = None
    equity_peak = START_PBTC

    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
            asset = d["asset"]
            close = int(d["close"])
            open_p = int(d["open"])
            t = d["t"]
        except Exception:
            out.write('{"action":"hold"}\n')
            out.flush()
            continue
        if asset not in positions:
            out.write('{"action":"hold"}\n')
            out.flush()
            continue

        if t != cur_t:
            cur_t = t
            step += 1

        # --- apply this asset's pending fill at this candle's open ---
        if asset in pending:
            kind, val = pending.pop(asset)
            if kind == "buy":
                reserved -= val
                qty = (val * FEE_NUM // FEE_DEN) * SCALE // open_p
                if qty > 0:
                    balance -= val
                    positions[asset] += qty
            else:
                proceeds = (val * open_p // SCALE) * FEE_NUM // FEE_DEN
                balance += proceeds
                positions[asset] -= val

        latest_close[asset] = close

        # --- update EMAs (integer fixed point) ---
        scaled = close * EMA_SCALE
        if seen[asset] == 0:
            ema_fast[asset] = scaled
            ema_slow[asset] = scaled
        else:
            ema_fast[asset] += (scaled - ema_fast[asset]) * FAST_K_NUM // FAST_K_DEN
            ema_slow[asset] += (scaled - ema_slow[asset]) * SLOW_K_NUM // SLOW_K_DEN
        seen[asset] += 1

        # --- own equity, tracked exactly like the engine's total holdings ---
        equity = balance
        for a in ASSETS:
            if positions[a]:
                equity += positions[a] * latest_close[a] // SCALE
        flat = all(positions[a] == 0 and a not in pending for a in ASSETS)
        if flat:
            # Fully flat: the drawdown peak resets to current equity, so a
            # past loss cannot keep the de-risk trigger armed forever.
            equity_peak = equity
        elif equity > equity_peak:
            equity_peak = equity

        decision = {"action": "hold"}

        # --- whole-book de-risk on our own drawdown ---
        if (not flat and step > pause_until
                and equity * 10000 < equity_peak * (10000 - EQ_DD_LIMIT)):
            liquidate = True
            pause_until = step + EQ_PAUSE

        if liquidate:
            if positions[asset] > 0 and asset not in pending:
                decision = {"action": "sell", "pct": 100}
                pending[asset] = ("sell", positions[asset])
                cooldown_until[asset] = step + COOLDOWN
            if flat:
                liquidate = False
        elif positions[asset] > 0:
            # --- manage an open position: exit when the trend turns ---
            fast = ema_fast[asset]
            slow = ema_slow[asset]
            if fast * 10000 < slow * (10000 - EXIT_THR):
                decision = {"action": "sell", "pct": 100}
                pending[asset] = ("sell", positions[asset])
                cooldown_until[asset] = step + COOLDOWN
        else:
            # --- consider an entry ---
            fast = ema_fast[asset]
            slow = ema_slow[asset]
            signal = (fast * 10000 > slow * (10000 + ENTRY_THR)
                      and scaled * 10000 > slow * (10000 + PRICE_THR))
            if signal:
                confirm[asset] += 1
            else:
                confirm[asset] = 0
            if (confirm[asset] >= CONFIRM
                    and step >= WARMUP and step <= NO_BUY_AFTER
                    and step > pause_until and step > cooldown_until[asset]
                    and asset not in pending and seen[asset] > SLOW_N):
                spend = equity * BUY_PCT // 100
                if spend > 0 and spend <= balance - reserved:
                    decision = {"action": "buy", "pct": BUY_PCT}
                    pending[asset] = ("buy", spend)
                    reserved += spend
                    confirm[asset] = 0

        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
