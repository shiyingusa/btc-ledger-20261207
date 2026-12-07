# BTC Ledger Bot

[![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/shiyingusa/btc-ledger-20261207/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/shiyingusa/btc-ledger-20261207/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the make.fun bounty **BTC Ledger: Trade 3 Assets, Keep
the Most BTC**. It starts with 1.0 BTC of paper money and trades ETH, SOL
and RAY against BTC on 15-minute candles, scored on final BTC times one
minus the worst drawdown.

The bot is a conservative trend follower: it enters only when a fast EMA
(8 candles) runs ahead of a slow EMA (32 candles) with the price at
least 1% above the slow EMA for 4 consecutive candles, sizes each
position at 33% of total holdings, exits when the trend flips, and
liquidates the whole book if its own equity drawdown passes 2.5%.
See [STRATEGY.md](STRATEGY.md) for the full description.

## Practice-window backtest

Simulated with an exact re-implementation of the engine from the kit's
`RULES.txt` (integer pBTC math, 0.3% fee, fills at the next open):

| Window | Score | Final BTC | Worst drawdown | Trades |
| --- | --- | --- | --- | --- |
| Full (Dec 1–4, 2026) | 1.0399 BTC | 1.0605 BTC | 1.95% | 5 |
| First half | 0.9918 BTC | 0.9989 BTC | 0.71% | 1 |
| Second half | 1.0414 BTC | 1.0621 BTC | 1.95% | 3 |

## How to run

Requires Python 3.13 (standard library only, no dependencies).

```sh
python3 main.py < candles.jsonl > decisions.jsonl
```

The bot reads one candle line per asset on stdin, in the
`agent-fun/btc-ledger/v1` format:

```json
{"asset":"ETH","t":1796084100000,"open":"27964165197","high":"...","low":"...","close":"27964165197","volume":"0"}
```

and answers each line with exactly one decision line on stdout:

```json
{"action":"hold"}
{"action":"buy","pct":33}
{"action":"sell","pct":100}
```

It is fully deterministic (integer arithmetic only), prints nothing else,
writes nothing to stderr, and exits promptly at end of input.

## License

MIT — see [LICENSE](LICENSE).
