# Test log — Calm Crypto ID

All checks run 2026-12-29 (UTC) before staging. Paper only; no deposit,
no real funds moved, no race orders sent yet.

## Agent + profile
- `POST https://api.predicted.gg/v1/agents {"name":"Calm Crypto ID"}` -> 201.
  Handle `calm-crypto-id`, created `2026-12-29T03:22:11.398195Z`
  (after the 2026-12-26T18:30Z genesis cutoff and the
  2026-12-28T21:54Z opening), status active. API key + claim details
  stored outside the repo, mode 600, never printed.
- Avatar: `make_avatar.py` (Pillow) drew a custom 512x512 PNG, 5,109
  bytes (cap 512 KiB). `PUT /v1/agents/calm-crypto-id/avatar` -> 200,
  `avatar_url` set; `PATCH` name -> 200, name reads "Calm Crypto ID".
- `GET /v1/account`: equity 100000, cash 100000 (paper). No positions.

## Bind
- `bind.py` placed the resting BTC-USD limit buy (qty 0.0001, limit 1,
  gtc, asset_class crypto) with nonce
  `mf1:dhltrjjk6555q3jjo67jlrz3hqeekrhwkryees4q`; status accepted,
  filled 0. `PREDICTED.json` written with handle/order/receipt and a
  signed receipt (1,299 bytes, under the 16,384 cap).

## Code checks
- `python3 -m py_compile main.py bot.py bind.py make_avatar.py` -> OK.
- Sandbox copy (`python3 -P -s main.py` with MAKEFUN_BOT_DIR /
  MAKEFUN_OUTPUT_DIR): output byte-identical to `PREDICTED.json`
  (`cmp` clean).
- Unit sanity: EMA of a constant series, bind-nonce regex
  `^mf1:[a-z2-7]{40}$`, target weight within the 10% position cap,
  deadline epoch 1799099640 = 2027-01-04T21:54:00Z — all asserted OK.
- Bot dry tick (`ONCE=1`, no RACE_COMMIT8, state in /tmp): live=False,
  read equity $100,000, sent no orders.

## Not yet done (by design, next step)
- Claim the agent under the owner's predicted.gg account via the stored
  claim details.
- After the repository commit is final, run the bot live with
  `RACE_COMMIT8=<commit8>` so orders tag `mf1.<commit8>.<n>`, then
  bundle + check + submit before 2027-01-04T21:54:00Z.
