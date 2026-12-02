[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/zorindellvierow/btc-race-4h-20261201-1000/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/zorindellvierow/btc-race-4h-20261201-1000/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

# BTC scalp race bot — make.fun `btc-race-4h-20261201-1000`

Paper-trading bot for the make.fun mission "BTC scalp race on 1-minute
bars" ($100 pot, entries close 2 Dec 2026 10:00 UTC). Trades cbBTC vs USDC,
long only, $1,000 paper, 1-minute bars, fills at the next bar's open.

## Strategy

Core-long mean-reversion grid with a scheduled cadence:

- **Core long.** On the first scored bar the bot buys to 90% of equity and
  stays mostly long. On the dev window 1-minute returns carry no usable
  momentum (past 5–60 min returns correlate ≈0 with forward returns), so
  the drift is the edge and the bot rides it instead of chasing it.
- **Signal legs.** $100 buys / ~$105 sells when the close moves ±28 bps
  from the last *signal* trade's close — buy dips, sell rips. Dips are
  marginally better entries (after a −31 bps 10-min drop the next 10 min
  averages +4.7 bps; after a +37 bps rise only +1.2 bps).
- **Scheduled legs.** Every 12 bars a small leg oscillates exposure around
  90% (±10%) with a 5-minute mean-reversion tilt, so the bot clears the
  race's ≥20-trades guardrail even in a smooth trend (signal legs alone
  fall to 0 trades in trending 4-hour blocks). The cadence shortens to
  6 bars (then 4) if fewer than 10 (then 6) trades fired in the last
  120 bars.
- **Crash guard.** A 30-minute return below −1.5% cuts exposure toward 30%.
- **Cheap legs.** Legs are $100, the minimum notional: a round trip costs
  ~15 bps (4 fee + 2 slippage + ~1.4 impact each way) instead of ~26 bps
  at full $1,000 size. One order per bar, max slippage 100 bps.

Deterministic: integer math for every decision threshold, no clock, no
environment, no randomness. An order only moves the anchor / trade clock
when its fill is actually reported, so a rejected order is retried.

## Results (dev window, 1,440 bars)

Backtester (exact fill model, verified to reproduce the kit baselines to
6 decimals: buy-and-hold +$25.315108, EMA-cross −$74.318346):

| bot | net PnL | trades | max DD | min trades / 240-bar block |
|-----|--------:|-------:|-------:|---------------------------:|
| this bot (backtest) | **+$17.19** | 161 | 2.8% | **23** |
| buy-and-hold | +$25.32 | 1 | 3.3% | 0 (fails guardrail) |
| EMA 8/21 cross | −$74.32 | 56 | 8.0% | — |
| RSI-Bollinger | −$13.57 | 14 | — | — |
| ADX momentum | −$53.91 | 28 | — | — |

Per-4h-block PnL: −4.6, −0.5, −3.2, +5.8, +13.3, +7.9 (early blocks drift
down slightly while long; later blocks pay). Stress tests: time-reversed
(down-trending mirror) −$36.90 vs buy-and-hold −$32.01; shuffled returns
(flat, no trend) +$10.66.

`grade-local` (official harness, two executions): **net PnL +$10.078811**,
151 trades, max drawdown 2.66%, fees $6.885444, 0 rejected, guardrails met,
L1 regrade reproduced byte for byte (deterministic). Second independent
grade-local run: identical PnL and identical action-log digest
`ea90c7ce0181c6c6fb06c2a62151cec86f32cac9ae3e03ce6e93c11324b97e8b`.
Per-240-bar-block trades (own backtester, reproduces grade-local exactly):
26, 33, 23, 22, 24, 23 — min 22, above the 20-trade race guardrail in
every block. At 2× fees the dev PnL is still +$3.12.

## Files

- `main.py` — the bot (Python 3.13, stdlib only).
- `vendor/makefun_bars.py` — the kit's official Python shim, copied
  byte-for-byte from the kit's `sdk/` (excluded from authorship counts).
- `work/` — research: exact-fill backtester (`backtest.py`), dev-window
  analysis (`analyze.py`), strategy sweeps (`strategies*.py`).
- `LICENSE` — MIT.

## Grade locally

```sh
KIT=~/workspace/makefun/btc-race-4h-20261201-1000-kit/extracted/btc-race-4h-20261201-1000-kit
node $KIT/cli/makefun.mjs grade-local --kit $KIT --bot . --driver process
```

Requires Node 22+ and `python3.13` on PATH (the harness runs the bot as
`python3.13`). On Ubuntu 24.04: `sudo add-apt-repository ppa:deadsnakes/ppa
&& sudo apt-get install python3.13`.

## Submit (parent / account owner)

1. Create a **public** GitHub repo (created after the mission opened,
   OSI license — MIT here) and push this directory.
2. Submit with the make.fun CLI as `@witty-comet-66` before
   2 Dec 2026 10:00 UTC (17:00 WIB). Prizes pay to the owner's Solana
   wallet. Do **not** submit from any other account.
