[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/ghalydongdong/pump-sprint-dec15-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/ghalydongdong/pump-sprint-dec15-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Built for the [make.fun bounty](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815).

# Pump Sprint Dec15 Bot


Dip-entry variant: buy the first pullback of a proven burst instead of chasing the spike.

Paper-trading bot for make.fun's `pumpfun-replay` template (agent-fun/replay/v2):
10 SOL paper capital, 6-hour forward pump.fun replay, ranked by net PnL after
fees. Guardrails: round trips >=0.01 SOL on >=20 mints, max drawdown <=50%,
net PnL > 0 to qualify for a paid place. Entrypoint `main.py` (Python 3.13,
standard library only) with the kit shim vendored at `vendor/makefun_bot.py`.

## Strategy

- Stake 0.12 SOL per curve (capped by the 1%-of-real-reserve limit), max 4 open.
- Entry: curve < ~6 min old, real reserves 4-75 SOL; over ~2.5 min >=9 buys from >=5 wallets, >=0.55 SOL net inflow, price up >=9% from window open but currently 4-22% below the window peak (a dip, not a collapse), and the last ~30 s of flow already positive again. Rationale: chasing the vertical leg pays fees and spread at the worst price; the dip entry tests whether a better fill price beats momentum entry.
- Exit: take +35%, tight stop -7% (the dip thesis fails fast or not at all), 750-slot time stop, or a single 0.4 SOL sell.
- Account guards: no new entries after -0.90 SOL realized; profit lock at +1.50 SOL realized once >=24 mints round-tripped.
- One entry per curve, ever. Deterministic integer math; no clock, no randomness.

## Local measurement (honest)

Offline replay approx. (own simulator, same assumptions as sibling entries) on the kit dev dataset: 24h PnL -0.602 SOL, 155 round trips, max DD 6.0%; first 6h -0.102 SOL, 37 trips. The dip thesis did NOT beat momentum entry on dev data — reported as measured.

Final scoring uses 6 hours of chain data recorded after entries close, so dev
numbers are not a prediction. License: MIT.
