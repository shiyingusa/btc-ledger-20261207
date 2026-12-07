# Strategy

## What the bot trades

The bot starts with 1.0 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. Prices arrive as integer strings in pBTC
per whole unit. The score is the final BTC multiplied by one minus the
worst drawdown, so a strategy that gains a little but suffers a deep
drawdown scores below a strategy that gains nothing at all. Everything
below is built around that: keep the drawdown small first, chase gains
second.

## Entries: only real trends, never chop

For each asset the bot keeps a fast EMA (8 candles) and a slow EMA
(32 candles) of the close, computed in exact integer fixed-point
arithmetic. It buys only when all three of these hold on the same candle:

1. **Trend:** the fast EMA is at least 0.30% above the slow EMA.
2. **Distance:** the close is at least 1.00% above the slow EMA. In a
   range-bound market the price hovers near its 32-candle average, so
   this is what keeps the bot out of chop: a crossover alone is not
   enough, the price has to have actually run away from its average.
3. **Persistence:** the two conditions above have held for 4 consecutive
   candles, so a one-candle wiggle cannot trigger a trade.

There is a 48-step warm-up before any trade, no new position is opened
after step 272 (an order decided on the last steps has no time to pay
for its fee), and after an exit the same asset is left alone for 8 steps.

## Size: one position per asset, a third of the book each

Each entry spends 33% of total holdings. When all three assets trend at
once — which is how the practice window's rally behaved — the book ends
up almost fully invested, so a real trend pays. When only one asset
trends, only a third of the book is at risk. The bot never pyramids into
an asset it already holds.

## Exits: trend flip, not a tight trailing stop

A position is sold in full when the fast EMA falls back below the slow
EMA by 0.10%. There is deliberately **no** per-asset trailing stop:
on 15-minute candles these assets routinely pull back 2–4% inside an
uptrend, so any trail tight enough to matter fires on noise and cuts
the ride short — in backtests a 1.5% trail turned a 6% winning rally
into a 1.4% one. The trend flip is slower but it only fires when the
trend itself has actually turned.

## Whole-book de-risk

The bot mirrors the engine's ledger internally — BTC balance, positions,
pending orders, fills at the next candle's open, the 0.3% fee — so it
always knows its own equity exactly as the grader will compute it. It
tracks that equity against the peak since the book last went fully
flat. If the drawdown from that peak passes 2.5%, it liquidates every
position and pauses new buys for 24 steps. The peak resets whenever the
book is flat, so an old loss can never keep the trigger armed forever
(a bug an earlier version of this bot had: it stopped trading for the
rest of the window after one bad morning).

## What the backtest showed (practice window, Dec 1–4 2026)

Simulated with an exact re-implementation of the engine from RULES.txt
(integer pBTC math, 0.3% fee, fills at the next open, end liquidation):

| Window | Score | Final BTC | Worst drawdown | Trades |
| --- | --- | --- | --- | --- |
| Full (288 steps) | 1.0399 BTC | 1.0605 BTC | 1.95% | 5 |
| First half | 0.9918 BTC | 0.9989 BTC | 0.71% | 1* |
| Second half | 1.0414 BTC | 1.0621 BTC | 1.95% | 3 |

\* In the first-half slice the round trip's sell falls outside the slice,
so only the buy counts there.

The first 2.5 days of the practice window were range-bound; the bot
stayed almost entirely out of them (one small losing round trip) and
then bought all three assets as the final day's rally started and rode
it to the end. On a time-reversed copy of the window (the rally turned
into a decline) it lost only 1.1% — the asymmetry is intentional:
missing a chop market costs little, catching a real trend pays a lot.

## Determinism

The bot uses integer arithmetic only. No randomness, no wall clock, no
network, no environment, no dictionary-order dependence. Two runs over
the practice window produce byte-identical decision logs. It reads
stdin to EOF, answers each line with exactly one JSON line, prints
nothing else, writes nothing to stderr, and exits promptly (the full
288-step window runs in ~0.2 s).
