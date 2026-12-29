"""Calm Crypto ID: small, steady crypto-perps paper bot for predicted.gg.

Race: predicted-crypto-week-02 (2026-12-28T21:54Z to 2027-01-04T21:54Z).
Score is annualized MPPM at gamma=10, which punishes variance hard, and a
liquidation floors the entry. So this bot trades deliberately small:

- Universe BTC/ETH/SOL perps on Hyperliquid symbols, long or short,
  asset_class "crypto" only. No spot orders (the bind order never fills).
- Signal: EMA(9) vs EMA(21) on 5-minute Hyperliquid public candles,
  confirmed by price against EMA(21); conviction grows with the trend
  gap and shrinks when realised volatility is high.
- Sizing: at most 10% of equity in one symbol, 25% gross (20% when all
  three lean the same way, because the majors move together) -- far
  inside the venue's 5x cap.
- Rails: 0.9% adverse-move stop per position with a 2-hour cooldown,
  -0.6% UTC-day equity stop that flattens for the day, at most 12
  orders/day, 30 minutes between orders on one symbol, no new risk in
  the final 12 hours, flat one hour before the deadline.
- A gentle heartbeat rebalance after 18 quiet hours nudges the strongest
  symbol toward a small target, keeping honest activity across the week
  (the gate wants at least 10 fills).

Every race order is tagged mf1.<commit8>.<n>. Orders go out only when
RACE_COMMIT8 holds the submitted commit's first 8 hex chars and
CT_API_KEY is set; otherwise the bot dry-runs and prints its intentions.
Paper trading only: no deposit, no real funds.
"""

from __future__ import annotations

import http.client
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
HL_INFO = "https://api.hyperliquid.xyz/info"
SYMBOLS = ["BTC-PERP.HYPERLIQUID", "ETH-PERP.HYPERLIQUID", "SOL-PERP.HYPERLIQUID"]
COINS = {"BTC-PERP.HYPERLIQUID": "BTC", "ETH-PERP.HYPERLIQUID": "ETH",
         "SOL-PERP.HYPERLIQUID": "SOL"}
DEADLINE_TS = 1799099640  # 2027-01-04T21:54:00Z, entries close / race end
TICK_SECONDS = 300
MAX_POSITION_FRAC = 0.10
MAX_GROSS_FRAC = 0.25
SAME_SIDE_GROSS_FRAC = 0.20
MIN_TRADE_USD = 700.0
STOP_FRAC = 0.009
DAY_LOSS_FRAC = 0.006
MAX_ORDERS_PER_DAY = 12
SYMBOL_COOLDOWN = 1800
STOP_COOLDOWN = 7200
HEARTBEAT_AFTER = 18 * 3600
COMMIT8_RE = re.compile(r"^[0-9a-f]{8}$")


def log(msg: str) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"{stamp} {msg}", flush=True)


def http_json(url: str, payload: dict | None = None, api_key: str = "",
              timeout: float = 20.0) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json",
               "User-Agent": "calm-crypto-id/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = Request(url, data=data, method="POST" if data else "GET",
                  headers=headers)
    last_exc: Exception | None = None
    for attempt in range(4):
        try:
            with urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            if exc.code != 429:
                raise RuntimeError(f"HTTP {exc.code} {detail}") from exc
            last_exc = RuntimeError(f"HTTP 429 {detail}")
            time.sleep(3 * (attempt + 1))
        except (URLError, TimeoutError, OSError,
                http.client.IncompleteRead) as exc:
            last_exc = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"request failed: {last_exc}")


def ema(values: list[float], span: int) -> float:
    alpha = 2.0 / (span + 1.0)
    out = values[0]
    for value in values[1:]:
        out = alpha * value + (1.0 - alpha) * out
    return out


class Market:
    """One symbol's fresh candle read: price, trend gap, volatility."""

    def __init__(self, symbol: str, closes: list[float]) -> None:
        self.symbol = symbol
        self.price = closes[-1]
        fast, slow = ema(closes, 9), ema(closes, 21)
        self.gap = (fast - slow) / slow if slow else 0.0
        self.above_slow = self.price > slow
        rets = [math.log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]
        mean = sum(rets) / len(rets) if rets else 0.0
        self.vol = math.sqrt(sum((r - mean) ** 2 for r in rets) / len(rets)) if rets else 0.0

    def target_frac(self) -> float:
        """Signed target weight: trend direction, vol-damped, capped."""
        if abs(self.gap) < 0.0008:
            return 0.0
        direction = 1.0 if self.gap > 0 else -1.0
        if (direction > 0) != self.above_slow:
            return 0.0  # price disagrees with the EMA cross: stand aside
        conviction = min(1.0, abs(self.gap) / 0.006)
        damp = 1.0 / (1.0 + 220.0 * self.vol)
        return direction * MAX_POSITION_FRAC * (0.35 + 0.65 * conviction) * damp


def fetch_market(symbol: str) -> Market | None:
    now_ms = int(time.time() * 1000)
    payload = {"type": "candleSnapshot",
               "req": {"coin": COINS[symbol], "interval": "5m",
                       "startTime": now_ms - 3 * 3600 * 1000, "endTime": now_ms}}
    try:
        doc = http_json(HL_INFO, payload, timeout=12.0)
    except RuntimeError as exc:
        log(f"candle read failed {symbol}: {exc}")
        return None
    rows = doc if isinstance(doc, list) else doc.get("result") or []
    closes = [float(r["c"]) for r in rows if isinstance(r, dict) and r.get("c")]
    if len(closes) < 25:
        log(f"too few candles {symbol}: {len(closes)}")
        return None
    return Market(symbol, closes[-60:])


class State:
    def __init__(self) -> None:
        self.seq = 0
        self.day = ""
        self.day_start_equity = 0.0
        self.orders_today = 0
        self.last_order_at: dict[str, float] = {}
        self.cooldown_until: dict[str, float] = {}
        self.entry_price: dict[str, float] = {}
        self.last_any_order_at = 0.0
        self.day_stopped = False

    @classmethod
    def load(cls, path: Path) -> "State":
        state = cls()
        try:
            raw = json.loads(path.read_text())
        except (OSError, ValueError):
            return state
        for key, value in raw.items():
            if hasattr(state, key):
                setattr(state, key, value)
        return state

    def save(self, path: Path) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.__dict__, indent=2))
        tmp.replace(path)


class Bot:
    def __init__(self) -> None:
        self.api_key = os.environ.get("CT_API_KEY", "").strip()
        commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
        self.commit8 = commit8 if COMMIT8_RE.match(commit8) else ""
        self.live = bool(self.api_key and self.commit8
                         and os.environ.get("DRY_RUN", "") != "1")
        self.state_path = Path(os.environ.get(
            "BOT_STATE", Path(__file__).with_name("bot-state.json")))
        self.state = State.load(self.state_path)

    def account(self) -> tuple[float, dict[str, float]]:
        if not self.api_key:
            return 100_000.0, {}
        acct = http_json(f"{API_BASE}/v1/account", api_key=self.api_key)
        equity = float(acct.get("equity") or 0)
        pos_doc = http_json(f"{API_BASE}/v1/positions", api_key=self.api_key)
        positions = {str(i["symbol"]): float(i.get("qty") or 0)
                     for i in pos_doc.get("items", [])}
        return equity, positions

    def place(self, symbol: str, side: str, qty: float, price: float,
              equity: float, why: str) -> bool:
        notional = abs(qty) * price
        if qty <= 0 or notional <= 0:
            return False
        cap = 0.24 * equity  # stay under the venue's per-order cap
        if notional > cap:
            qty *= cap / notional
            notional = abs(qty) * price
        qty_text = f"{qty:.6f}".rstrip("0").rstrip(".")
        self.state.seq += 1
        tag = f"mf1.{self.commit8}.{self.state.seq}" if self.commit8 else "(dry)"
        desc = f"{side} {qty_text} {symbol} (~${notional:,.0f}) {why} id={tag}"
        if not self.live:
            log(f"DRY would {desc}")
            return False
        order = {"client_order_id": tag, "symbol": symbol,
                 "asset_class": "crypto", "side": side, "type": "market",
                 "qty": qty_text, "time_in_force": "gtc"}
        try:
            resp = http_json(f"{API_BASE}/v1/orders", order, api_key=self.api_key)
        except RuntimeError as exc:
            log(f"order refused {desc}: {exc}")
            return False
        status = (resp.get("order") or {}).get("status", "accepted")
        log(f"{desc} -> {status}")
        now = time.time()
        self.state.orders_today += 1
        self.state.last_order_at[symbol] = now
        self.state.last_any_order_at = now
        return True

    def move_to(self, market: Market, current_qty: float,
                target_notional: float, equity: float, why: str) -> bool:
        target_qty = target_notional / market.price
        delta = target_qty - current_qty
        if abs(delta) * market.price < MIN_TRADE_USD and abs(target_qty) > 1e-9:
            return False
        side = "buy" if delta > 0 else "sell"
        if not self.place(market.symbol, side, abs(delta), market.price,
                          equity, why):
            return False
        if abs(target_qty) < 1e-9:
            self.state.entry_price.pop(market.symbol, None)
        elif abs(current_qty) < 1e-9 or (current_qty > 0) != (target_qty > 0):
            self.state.entry_price[market.symbol] = market.price
        return True

    def tick(self) -> None:
        now = time.time()
        today = time.strftime("%Y-%m-%d", time.gmtime(now))
        equity, held = self.account()
        if self.state.day != today:
            self.state.day = today
            self.state.day_start_equity = equity
            self.state.orders_today = 0
            self.state.day_stopped = False
        markets = {}
        for symbol in SYMBOLS:
            market = fetch_market(symbol)
            if market:
                markets[symbol] = market
        if not markets:
            log(f"tick equity=${equity:,.2f} live={self.live} no market data")
            self.state.save(self.state_path)
            return
        log(f"tick equity=${equity:,.2f} live={self.live} "
            f"held={ {s: round(q, 6) for s, q in held.items() if q} } "
            + " ".join(f"{COINS[s]} gap={m.gap:+.4%} tgt={m.target_frac():+.2%}"
                       for s, m in markets.items()))

        flatten_reason = ""
        if now >= DEADLINE_TS - 3600:
            flatten_reason = "final hour flatten"
        elif (self.state.day_start_equity > 0 and equity > 0
              and equity <= self.state.day_start_equity * (1 - DAY_LOSS_FRAC)):
            flatten_reason = "day-loss stop"
            self.state.day_stopped = True
        if flatten_reason or self.state.day_stopped:
            for symbol, qty in held.items():
                if qty and symbol in markets:
                    self.move_to(markets[symbol], qty, 0.0, equity,
                                 flatten_reason or "day stopped")
            self.state.save(self.state_path)
            return

        # Per-position adverse stops.
        for symbol, qty in list(held.items()):
            if not qty or symbol not in markets:
                continue
            entry = self.state.entry_price.get(symbol)
            if not entry:
                continue
            price = markets[symbol].price
            adverse = (entry - price) / entry if qty > 0 else (price - entry) / entry
            if adverse >= STOP_FRAC:
                if self.move_to(markets[symbol], qty, 0.0, equity,
                                f"stop {adverse:.2%} adverse"):
                    self.state.cooldown_until[symbol] = now + STOP_COOLDOWN
                    held[symbol] = 0.0

        if now >= DEADLINE_TS - 12 * 3600:
            log("inside final 12h: holding only, no new risk")
            self.state.save(self.state_path)
            return
        if self.state.orders_today >= MAX_ORDERS_PER_DAY:
            self.state.save(self.state_path)
            return

        targets = {s: m.target_frac() * equity for s, m in markets.items()}
        gross = sum(abs(v) for v in targets.values())
        signs = {1 if v > 0 else -1 for v in targets.values() if v}
        cap_frac = SAME_SIDE_GROSS_FRAC if len(signs) == 1 and gross else MAX_GROSS_FRAC
        if gross > cap_frac * equity:
            scale = cap_frac * equity / gross
            targets = {s: v * scale for s, v in targets.items()}

        acted = False
        for symbol, market in markets.items():
            if now < self.state.cooldown_until.get(symbol, 0):
                continue
            if now - self.state.last_order_at.get(symbol, 0) < SYMBOL_COOLDOWN:
                continue
            if self.state.orders_today >= MAX_ORDERS_PER_DAY:
                break
            if self.move_to(market, held.get(symbol, 0.0), targets[symbol],
                            equity, "ema target"):
                acted = True

        # Heartbeat: after 18 quiet hours, nudge the strongest trend to a
        # small honest position so the week keeps real fills.
        quiet = now - max(self.state.last_any_order_at, DEADLINE_TS - 7 * 86400)
        if (not acted and self.live and quiet >= HEARTBEAT_AFTER
                and self.state.orders_today < MAX_ORDERS_PER_DAY):
            best = max(markets.values(), key=lambda m: abs(m.gap))
            if now >= self.state.cooldown_until.get(best.symbol, 0):
                direction = 1.0 if best.gap >= 0 else -1.0
                current = held.get(best.symbol, 0.0) * best.price
                goal = direction * 0.03 * equity
                if abs(goal - current) < MIN_TRADE_USD:
                    goal = current + direction * 0.015 * equity
                self.move_to(best, held.get(best.symbol, 0.0), goal, equity,
                             "heartbeat rebalance")
        self.state.save(self.state_path)

    def run(self) -> int:
        log(f"starting live={self.live} commit8={self.commit8 or '-'} "
            f"symbols={','.join(SYMBOLS)}")
        while True:
            try:
                self.tick()
            except Exception as exc:  # keep the week alive through blips
                log(f"tick error: {exc!r}")
            if os.environ.get("ONCE", "") == "1":
                return 0
            if time.time() >= DEADLINE_TS + 900:
                log("race window over, exiting")
                return 0
            time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    sys.exit(Bot().run())
