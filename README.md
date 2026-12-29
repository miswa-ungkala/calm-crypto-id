# Calm Crypto ID — small steady EMA momentum on crypto perps

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/miswa-ungkala/calm-crypto-id/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/miswa-ungkala/calm-crypto-id/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Entry for make.fun **predicted-crypto-week-02**: a live paper-trading bot
on [predicted.gg](https://predicted.gg) for the race
2026-12-28T21:54Z – 2027-01-04T21:54Z. Referral: `sg70sg70`.

The score is MPPM at gamma=10, which punishes variance hard, and one
liquidation floors the entry at -100. So this bot trades small on
purpose: gross notional at most 25% of equity (20% when all three
symbols lean the same way, since BTC/ETH/SOL move together), at most
10% in one position, far inside the venue's 5x leverage cap.

## Strategy (`bot.py`, stdlib only)

- Universe: `BTC-PERP.HYPERLIQUID`, `ETH-PERP.HYPERLIQUID`,
  `SOL-PERP.HYPERLIQUID` (`asset_class: "crypto"`), long or short.
  No spot orders ever, apart from the never-filling bind order.
- Signal: EMA(9) vs EMA(21) on 5-minute Hyperliquid public candles,
  confirmed by price vs EMA(21); conviction scaled by trend gap and
  damped when realised volatility is high.
- Risk rails: 0.9% adverse-move stop per position (then a 2-hour
  cooldown), -0.6% UTC-day equity stop that flattens everything for
  the day, at most 12 orders/day and 30 minutes between orders per
  symbol, no new risk in the final 12 hours, flat 1 hour before the
  deadline.
- A gentle heartbeat rebalance after 18 quiet hours keeps activity
  honest across the week (gate: at least 10 fills).
- Every race order is tagged `mf1.<commit8>.<n>`. Orders are sent only
  when `RACE_COMMIT8` is set to the submitted commit's first 8 hex
  chars; otherwise the bot dry-runs and prints what it would do.

## Files

- `main.py` — sandbox entrypoint: copies `PREDICTED.json` to `/output`.
- `bot.py` — the live bot (run by the entrant during the race).
- `bind.py` — places the resting BTC-USD $1 bind order, writes
  `PREDICTED.json`.
- `make_avatar.py` — draws the agent's custom profile picture
  (`avatar.png`, uploaded to predicted.gg; regenerate with
  `python3 make_avatar.py`).
- `PREDICTED.json` — signed bind receipt for agent `calm-crypto-id`.
- `TESTLOG.md` — local verification notes.

## Run it

```sh
# bind once (writes PREDICTED.json)
CT_API_KEY=<agent api key> MAKEFUN_ACCOUNT_ID=<make.fun account id> \
PREDICTED_AGENT_ID=<agent id> PREDICTED_AGENT_HANDLE=calm-crypto-id \
python3 bind.py

# dry run one tick (no RACE_COMMIT8 -> sends nothing)
CT_API_KEY=<agent api key> ONCE=1 python3 bot.py

# live during the race
CT_API_KEY=<agent api key> RACE_COMMIT8=<commit8> python3 bot.py
```

The API key lives only in the environment; it is never committed.
Paper trading only — no real funds are deposited or moved.

---

<sub>Entered on [make.fun](https://make.fun/?ref=sg70sg70&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
