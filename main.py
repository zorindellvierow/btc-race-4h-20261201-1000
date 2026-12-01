"""BTC scalp bot for make.fun mission btc-race-4h-20261201-1000.

Strategy: core-long mean-reversion grid with a scheduled cadence.
  * Buy to 90% of equity on the first scored bar and stay mostly long:
    1-minute bars carry no usable momentum (past 5-60m returns correlate
    ~0 with forward returns on the dev window), so the drift is the edge
    and the bot rides it instead of chasing it.
  * Signal legs ($100 buys / ~$105 sells) when the close moves +/-28 bps
    from the last *signal* trade's close: buy dips, sell rips. Dips are
    marginally better entries (after a -31 bps 10m drop the next 10m
    averages +4.7 bps; after a +37 bps rise only +1.2 bps).
  * Scheduled legs every 12 bars oscillate exposure around 90% (+/-10%)
    with a 5-minute mean-reversion tilt, so the bot always clears the
    race's >=20-trades guardrail even in a smooth trend (signal legs
    alone fall to 0 trades in trending 4h blocks). The cadence shortens
    to 6 bars (then 4) if fewer than 10 (then 6) trades fired in the
    last 120 bars.
  * Crash guard: a 30-minute return below -1.5% cuts exposure toward 30%.
  * Legs are $100, the minimum notional: at that size a round trip costs
    ~15 bps (4 fee + 2 slippage + ~1.4 impact each way) instead of ~26 bps
    at full $1,000 size. One order per bar, max slippage 100 bps.

Deterministic: integer math for every decision threshold, no clock,
no environment, no randomness. State is derived only from the batches
and fills the harness sends; an order only moves the anchor / trade
clock when its fill is actually reported.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

SYMBOL = "CBBTC"
LEG = 100_000_000            # $100 buy leg, micro-USDC (minimum notional)
SELL_TARGET = 105_000_000   # ~$105 sell leg (buffer over the $100 floor)
TARGET_BPS = 9000            # target exposure: 90% of equity
BAND_BPS = 1000              # scheduled legs oscillate within +/-10%
MIN_EXP_BPS = 5000           # never sell below 50% exposure (except crash guard)
SPACING_BPS = 28             # signal legs fire at +/-28 bps from the anchor
SCHED_EVERY = 12             # scheduled leg at least every 12 bars
MAX_SLIP_BPS = 100           # max slippage, 1%
CRASH_30M_BPS = -150         # crash guard: 30m return below -1.5%
CRASH_FLOOR_BPS = 3000       # ... cut exposure toward 30%
MIN_NOTIONAL = 100_000_000   # $100


class Bot:
    def __init__(self):
        self.closes = []          # closes seen, ints
        self.anchor = None        # close at the last filled SIGNAL trade
        self.last_trade_seq = -10 ** 9
        self.trade_seqs = []      # seqs of filled trades (adaptive cadence)
        self.pending = None       # {"close": int, "signal": bool} for last order

    def ret(self, w):
        """Return over the last w bars as a float ratio, 0.0 if too few bars."""
        n = len(self.closes)
        if n <= w:
            return 0.0
        return self.closes[-1] / self.closes[-1 - w] - 1.0

    def _buy(self, amount):
        return [{"side": "buy", "symbol": SYMBOL,
                 "notional_quote_units": int(amount),
                 "max_slippage_bps": MAX_SLIP_BPS}]

    def _sell(self, state, amount, close):
        held = state.positions.get(SYMBOL)
        if held is None or held.qty <= 0:
            return []
        # Size qty for ~2% above the target value so truncation at the
        # $100 min-notional floor can never reject the leg.
        qty = amount * 102 * 10 ** 7 // (100 * close)
        qty = min(qty, held.qty)
        if qty <= 0:
            return []
        if state.value(SYMBOL, qty, close) < MIN_NOTIONAL:
            return []
        return [{"side": "sell", "symbol": SYMBOL, "qty": int(qty),
                 "max_slippage_bps": MAX_SLIP_BPS}]

    def on_batch(self, state, batch):
        # Commit (or drop) the order sent on the previous batch, based on
        # what this batch reports. Only a real fill moves the anchor and
        # the trade clock, so a rejected order is simply retried.
        if self.pending is not None:
            filled = any(
                isinstance(f, dict) and f.get("status") == "filled"
                and not str(f.get("client_id", "")).startswith("_")
                for f in batch.get("fills", [])
            )
            if filled:
                if self.pending["signal"]:
                    self.anchor = self.pending["close"]
                self.last_trade_seq = state.seq
                self.trade_seqs.append(state.seq)
            self.pending = None

        if state.warming_up:
            return []
        close = state.close(SYMBOL)
        if close is None:
            return []
        self.closes.append(close)

        equity = state.equity
        cash = state.cash
        held = state.positions.get(SYMBOL)
        pos_val = state.value(SYMBOL, held.qty if held else 0, close)
        exp_bps = pos_val * 10000 // equity if equity > 0 else 0

        # First scored bar: buy the core to 90% of equity.
        if self.anchor is None:
            need = equity * TARGET_BPS // 10000 - pos_val
            if need >= MIN_NOTIONAL and cash >= need:
                amount = min(need, cash, state.weight_room(SYMBOL))
                if amount >= MIN_NOTIONAL:
                    self.pending = {"close": close, "signal": True}
                    return self._buy(amount)
            return []

        # Crash guard: 30m return below -1.5% -> cut toward 30% exposure.
        if self.ret(30) * 10000 < CRASH_30M_BPS and exp_bps > CRASH_FLOOR_BPS:
            room = pos_val - equity * CRASH_FLOOR_BPS // 10000
            amount = min(2 * LEG, room)
            if amount >= MIN_NOTIONAL:
                order = self._sell(state, amount, close)
                if order:
                    self.pending = {"close": close, "signal": True}
                    return order

        # Signal leg: buy a dip of SPACING_BPS below the anchor.
        if (close * 10000 <= self.anchor * (10000 - SPACING_BPS)
                and exp_bps < 10000):
            room = equity - pos_val
            amount = min(LEG, room, cash)
            if amount >= MIN_NOTIONAL:
                self.pending = {"close": close, "signal": True}
                return self._buy(amount)

        # Signal leg: sell a rip of SPACING_BPS above the anchor.
        if (close * 10000 >= self.anchor * (10000 + SPACING_BPS)
                and exp_bps > MIN_EXP_BPS):
            room = pos_val - equity * MIN_EXP_BPS // 10000
            amount = min(SELL_TARGET, room)
            if amount >= MIN_NOTIONAL:
                order = self._sell(state, amount, close)
                if order:
                    self.pending = {"close": close, "signal": True}
                    return order

        # Scheduled leg: keep the trade count up, oscillating exposure
        # around the 90% target. Cadence shortens if the recent pace is
        # below the ~20-trades-per-240-bars guardrail pace.
        interval = SCHED_EVERY
        recent = [t for t in self.trade_seqs if t > state.seq - 120]
        if len(recent) < 6:
            interval = 4
        elif len(recent) < 10:
            interval = 6
        if state.seq - self.last_trade_seq >= interval:
            if exp_bps < TARGET_BPS - BAND_BPS:
                amount = min(LEG, cash)
                if amount >= MIN_NOTIONAL:
                    self.pending = {"close": close, "signal": False}
                    return self._buy(amount)
            elif exp_bps > TARGET_BPS + BAND_BPS:
                room = pos_val - equity * (TARGET_BPS + BAND_BPS) // 10000
                amount = min(SELL_TARGET, room)
                if amount >= MIN_NOTIONAL:
                    order = self._sell(state, amount, close)
                    if order:
                        self.pending = {"close": close, "signal": False}
                        return order
            else:
                # Inside the band: trade with the 5-minute tilt
                # (buy dips, sell rips).
                if self.ret(5) < 0 and cash >= LEG and exp_bps < 10000:
                    self.pending = {"close": close, "signal": False}
                    return self._buy(LEG)
                if self.ret(5) >= 0 and exp_bps > MIN_EXP_BPS:
                    order = self._sell(state, SELL_TARGET, close)
                    if order:
                        self.pending = {"close": close, "signal": False}
                        return order
        return []


if __name__ == "__main__":
    makefun_bars.run(Bot().on_batch)
