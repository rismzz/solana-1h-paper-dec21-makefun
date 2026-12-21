"""Staged-entry Solana hourly-bar bot (bars-replay/v1, 72h forward window).

The hello names seven assets; each batch carries one hourly bar per asset and
orders decided on a bar fill at the next bar's open. Fees are 10 bps plus
5 bps modelled slippage, positions are capped at 25% of equity per name, and
a paid place needs net PnL above the equal-weight buy-and-hold baseline with
at least 8 trades and drawdown under 25%.

Design, from replaying the kit dev window in rolling 72h slices plus its
sign-flipped mirror (so the rules are not fitted to one direction):

* Enter staged, not all-in: 85% equal-weight on the first tradable bar. The
  first 12 hours carry no signal yet, and holding 15% back cost little in the
  mirrored up-tape while softening every falling slice.
* Re-size only every 12 bars. Faster checks (6h/8h) whipsawed in both tapes:
  hourly Solana alts mean-revert, so churn paid ~25 bps a round trip to
  re-enter worse. At each check the equal-weight index's 12h drift picks the
  exposure rung (98.5% flat/up, 45% soft, 18% clear downtrend), with 6h
  breadth as a veto and a further cut if equity is 10% under its peak.
* Tilt mildly, never concentrate: each name's weight leans on a dual-horizon
  relative-strength score (12h and 24h drift versus the index), clipped so
  no name leaves the 0.4x-1.7x band, and a name in freefall (24h under -12%
  and lagging the index by 8%+) is dropped until it recovers.
* A 3%-of-equity no-trade band keeps small drift untraded. Sell proceeds
  cannot fund buys in the same reply, so a rebalance that sells stores its
  targets and the next bar completes the buy leg against them.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

CHECK_EVERY = 12        # bars between exposure checks
STAGED_ENTRY = 0.85     # first-bar exposure, before any signal exists
RUNGS = (0.985, 0.45, 0.18)   # exposure: flat/up, soft, downtrend
NAME_CAP = 0.235        # per-name cap, safely under the harness 25%
BAND = 0.03             # no-trade band, fraction of equity
MIN_TRADE = 200_000_000  # 200 USDC in quote units; dust trades only pay fees
SLIP_BPS = 250          # max_slippage_bps on every order

closes = {}             # symbol -> [close, ...] in arrival order
peak_equity = 0
queued_targets = None   # rebalance targets whose buy leg waits one bar


def drift(symbol, lag):
    """Close-to-close return over `lag` bars, or None while history is short."""
    series = closes.get(symbol) or []
    if len(series) <= lag or series[-1 - lag] <= 0:
        return None
    return series[-1] / series[-1 - lag] - 1.0


def index_drift(symbols, lag):
    known = [d for d in (drift(s, lag) for s in symbols) if d is not None]
    return sum(known) / len(known) if known else 0.0


def exposure_rung(state, symbols):
    """Total exposure fraction for this check, from drift, breadth, drawdown."""
    if state.seq == 0:
        return STAGED_ENTRY
    trend = index_drift(symbols, 12)
    if trend > -0.005:
        exposure = RUNGS[0]
    elif trend > -0.02:
        exposure = RUNGS[1]
    else:
        exposure = RUNGS[2]
    rising = sum(1 for s in symbols if (drift(s, 6) or 0.0) > 0)
    if rising <= 2 and trend < 0:
        exposure = min(exposure, 0.45)
    if peak_equity and state.equity < 0.90 * peak_equity:
        exposure *= 0.6
    return exposure


def target_values(state, symbols):
    """Target holding value per symbol, in quote units."""
    exposure = exposure_rung(state, symbols)
    idx12 = index_drift(symbols, 12)
    idx24 = index_drift(symbols, 24)
    lean = {}
    for s in symbols:
        score = 0.65 * ((drift(s, 12) or 0.0) - idx12) \
            + 0.35 * ((drift(s, 24) or 0.0) - idx24)
        weight = max(0.4, min(1.7, 1.0 + 1.5 * score))
        day = drift(s, 24)
        if day is not None and day < -0.12 and (drift(s, 12) or 0.0) - idx12 < -0.08:
            weight = 0.0    # freefalling laggard: sit it out
        lean[s] = weight
    total = sum(lean.values()) or 1.0
    return {s: min(NAME_CAP, exposure * lean[s] / total) * state.equity
            for s in symbols}


def held_value(state, symbol):
    held = state.positions.get(symbol)
    return state.value(symbol, held.qty) if held and held.qty > 0 else 0


def sell_orders(state, symbols, targets):
    orders = []
    for s in symbols:
        held = state.positions.get(s)
        if not held or held.qty <= 0:
            continue
        value = held_value(state, s)
        excess = value - targets.get(s, 0.0)
        if value > 0 and excess > BAND * state.equity:
            frac = min(1.0, excess / value)
            qty = held.qty if frac > 0.92 else int(held.qty * frac)
            if qty > 0:
                orders.append({"side": "sell", "symbol": s, "qty": qty,
                               "max_slippage_bps": SLIP_BPS})
    return orders


def buy_orders(state, symbols, targets):
    orders = []
    cash = state.cash
    floor = max(MIN_TRADE,
                int(state.hello["fees"]["min_notional_quote_units"]))
    for s in symbols:
        gap = targets.get(s, 0.0) - held_value(state, s)
        if gap <= BAND * state.equity:
            continue
        spend = int(min(gap, cash * 0.995, state.weight_room(s)))
        if spend >= floor:
            orders.append({"side": "buy", "symbol": s,
                           "notional_quote_units": spend,
                           "max_slippage_bps": SLIP_BPS})
            cash -= spend
    return orders


def on_batch(state, batch):
    global peak_equity, queued_targets
    for bar in batch["bars"]:
        closes.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []
    # Sorted so order construction is identical on every replay, whatever
    # order the hello listed the universe in.
    symbols = sorted(s["symbol"] for s in state.hello["symbols"]
                     if closes.get(s["symbol"]))
    if not symbols or state.equity <= 0:
        return []
    peak_equity = max(peak_equity, state.equity)

    if queued_targets is not None:
        targets, queued_targets = queued_targets, None
        return buy_orders(state, symbols, targets)
    if state.seq % CHECK_EVERY != 0:
        return []

    targets = target_values(state, symbols)
    sells = sell_orders(state, symbols, targets)
    if sells:
        queued_targets = targets
    orders = sells + buy_orders(state, symbols, targets)
    return orders[:state.hello["caps"]["max_orders_per_bar"]]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
