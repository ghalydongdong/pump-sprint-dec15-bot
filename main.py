#!/usr/bin/env python3
"""Dec-15 sprint bot: buy the first dip of a proven burst, not the spike.

Chasing the vertical part of a pump.fun burst pays the spread and
the 1.25% round-trip fees at the worst price. This variant waits
for proof first and a pullback second: over a ~2.5-minute window
the curve must show  >=9 buys from >=5 wallets and >=0.55 SOL net
inflow with price up >=9% from the window open, but the current
price must sit 4-22% below the window peak (a dip, not a collapse)
while the last ~30 seconds of flow are already positive again.

0.12 SOL per curve, up to 4 open, real reserves 4-75 SOL, curve
under ~6 minutes old. Exits: take +35%, stop -7% (the dip thesis
is wrong fast or not at all), 750-slot time stop, or a 0.4 SOL
single sell. Account guards: no new entries after 0.90 SOL
realized losses; profit lock at +1.50 SOL realized once 24 mints
have round-tripped. One entry per curve, ever.

Deterministic: no clock, no randomness, integer math only.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
STAKE = 120_000_000            # 0.20 SOL
MIN_STAKE = 40_000_000
MAX_OPEN = 4
BUY_SLIP, SELL_SLIP = 500, 10000
WINDOW = 375                   # ~2.5 min proof window
REBOUND_SPAN = 75              # last ~30 s must be net buying again
MAX_AGE = 900                  # enter within ~6 min of creation
NEED_BUYS, NEED_WALLETS = 9, 5
NEED_FLOW = 550_000_000        # 0.9 SOL net inflow over the window
RISE_MIN = 900                # price up >= 12% from window open
DIP_LO, DIP_HI = 400, 2200     # price 6-18% below window peak
TOP_SHARE_MAX = 5800
RES_LO, RES_HI = 4 * SOL, 75 * SOL
TAKE_BPS, STOP_BPS = 3200, 700
HOLD_MAX = 750
DUMP = 400_000_000
LOSS_CAP = 900_000_000
PROFIT_LOCK = 1_500_000_000
LOCK_MIN_MINTS = 24


class Track:
    __slots__ = ("born", "tape", "done", "entry_slot")

    def __init__(self, born):
        self.born, self.tape, self.done, self.entry_slot = born, [], False, -1


TRACKS = {}
PENDING_BUY, PENDING_SELL = set(), set()
REALIZED = 0
CLOSED_MINTS = set()
COST = {}


def on_batch(state, batch):
    global REALIZED
    slot = state.slot
    for fill in batch["fills"]:
        mint = fill["mint"]
        if fill["side"] == "buy":
            PENDING_BUY.discard(mint)
            if fill["status"] == "filled":
                COST[mint] = int(fill["quote_lamports"])
                t = TRACKS.get(mint)
                if t is not None:
                    t.done, t.entry_slot = True, fill["slot"]
        else:
            PENDING_SELL.discard(mint)
            if fill["status"] == "filled":
                REALIZED += int(fill["quote_lamports"]) - COST.pop(mint, 0)
                CLOSED_MINTS.add(mint)
    live, seen = [], set()
    for e in batch["events"]:
        mint = e["mint"]
        if e["event"] == "CreateEvent":
            TRACKS.setdefault(mint, Track(e["slot"]))
        elif e["event"] == "TradeEvent":
            t = TRACKS.get(mint)
            if t is None:
                t = TRACKS[mint] = Track(e["slot"])
            t.tape.append((e["slot"], bool(e["is_buy"]), int(e["sol_amount"]),
                           e["user"], int(e["virtual_quote_reserves"]),
                           int(e["virtual_token_reserves"])))
            while t.tape and t.tape[0][0] <= slot - WINDOW:
                t.tape.pop(0)
            if mint not in seen:
                seen.add(mint)
                live.append(mint)
    orders = []
    limit = state.hello["caps"]["max_orders_per_batch"]
    for mint, hold in list(state.positions.items()):
        if len(orders) >= limit:
            return orders
        if mint in PENDING_SELL or hold.cost_lamports <= 0:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete or curve.virtual_token_reserves <= 0:
            continue
        value = hold.token_amount * curve.virtual_quote_reserves // curve.virtual_token_reserves
        gain_bps = value * 10000 // hold.cost_lamports - 10000
        t = TRACKS.get(mint)
        sell = gain_bps >= TAKE_BPS or gain_bps <= -STOP_BPS
        if t is not None and t.entry_slot >= 0 and slot - t.entry_slot > HOLD_MAX:
            sell = True
        if not sell and t is not None:
            recent = _read(t, slot, REBOUND_SPAN)
            if recent is not None and recent["worst_sell"] >= DUMP:
                sell = True
        if sell:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": hold.token_amount,
                           "max_slippage_bps": SELL_SLIP})
            PENDING_SELL.add(mint)
    if REALIZED <= -LOSS_CAP:
        return orders
    if REALIZED >= PROFIT_LOCK and len(CLOSED_MINTS) >= LOCK_MIN_MINTS:
        return orders
    room = min(MAX_OPEN, state.hello["caps"]["max_open_positions"]) \
        - state.committed_position_count()
    cash, tx = state.free_cash_lamports(), state.tx_fee_lamports()
    for mint in live:
        if room <= 0 or len(orders) >= limit:
            break
        t, curve = TRACKS[mint], state.curves.get(mint)
        if curve is None or curve.complete or t.done:
            continue
        if mint in state.positions or mint in PENDING_BUY:
            continue
        if slot - t.born > MAX_AGE:
            continue
        if not RES_LO <= curve.real_quote_reserves <= RES_HI:
            continue
        s = _read(t, slot, WINDOW)
        if s is None or s["flow"] < NEED_FLOW or s["buys"] < NEED_BUYS:
            continue
        if s["wallets"] < NEED_WALLETS or s["top"] > TOP_SHARE_MAX:
            continue
        rise = _bps(s["last"], s["first"])
        dip = _bps(s["peak"], s["last"])  # how far peak sits above price
        if rise is None or dip is None:
            continue
        if rise < RISE_MIN or not DIP_LO <= dip <= DIP_HI:
            continue
        rebound = _read(t, slot, REBOUND_SPAN)
        if rebound is None or rebound["flow"] <= 0:
            continue
        size = min(STAKE, state.max_buy_lamports(mint))
        if size < MIN_STAKE or cash < size + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": size,
                       "max_slippage_bps": BUY_SLIP})
        PENDING_BUY.add(mint)
        cash -= size + tx
        room -= 1
    return orders


def _bps(top, base):
    if top[1] <= 0 or base[1] <= 0 or base[0] <= 0:
        return None
    return top[0] * base[1] * 10000 // (top[1] * base[0]) - 10000


def _read(t, slot, span):
    fresh = [x for x in t.tape if x[0] > slot - span]
    if not fresh:
        return None
    flow = buys = buy_flow = worst_sell = 0
    per_wallet = {}
    peak = (0, 1)
    for _, is_buy, amount, user, num, den in fresh:
        if num * peak[1] > peak[0] * den:
            peak = (num, den)
        if is_buy:
            flow += amount
            buy_flow += amount
            buys += 1
            per_wallet[user] = per_wallet.get(user, 0) + amount
        else:
            flow -= amount
            worst_sell = max(worst_sell, amount)
    top = max(per_wallet.values()) * 10000 // buy_flow if buy_flow else 10000
    return {"flow": flow, "buys": buys, "wallets": len(per_wallet), "top": top,
            "worst_sell": worst_sell,
            "first": (fresh[0][4], fresh[0][5]),
            "last": (fresh[-1][4], fresh[-1][5]), "peak": peak}


if __name__ == "__main__":
    makefun_bot.run(on_batch)
