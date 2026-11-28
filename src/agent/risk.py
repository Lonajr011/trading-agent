"""Hard deterministic risk layer. Checked before EVERY order. No model output reaches here
except through an OrderIntent, and this module only ever shrinks or rejects intents.

Kill switch:
  * Armed by touching `kill_switch_file` (operator) OR by a drawdown breach (automatic).
  * Automatic trips are LATCHED to `latch_file` so a restart does not clear them.
  * While killed, only reduce-only orders pass (so the system can flatten).
  * Clearing requires an operator: delete the KILL file and call `operator_reset(token)`.
"""
from __future__ import annotations

import json
import time
import tomllib
from datetime import datetime
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .config import RiskLimits
from .state_engine import Snapshot
from .types import OrderIntent, Portfolio

DAY_MS = 86_400_000


@dataclass(frozen=True)
class RiskVerdict:
    approved: bool
    qty: float
    reasons: tuple[str, ...]


class RiskManager:
    def __init__(self, limits: RiskLimits, root: str | Path = ".", blackouts_file: str | None = "config/blackouts.toml"):
        self.lim = limits
        self.blackouts: list[tuple[str, int, int, str]] = []
        bp = Path(root) / blackouts_file if blackouts_file else None
        if bp and bp.exists():
            for w in tomllib.loads(bp.read_text()).get("window", []):
                ms = lambda s: int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
                self.blackouts.append((w["symbol"], ms(w["start"]), ms(w["end"]), w["label"]))
        self.kill_path = Path(root) / limits.kill_switch_file
        self.latch_path = Path(root) / limits.latch_file
        self._order_times: deque[int] = deque()
        self.flatten_requested = False

    # ---- kill switch -----------------------------------------------------
    def killed(self) -> tuple[bool, str]:
        if self.kill_path.exists():
            return True, "kill switch file present"
        if self.latch_path.exists():
            return True, "latched: " + json.loads(self.latch_path.read_text()).get("reason", "?")
        return False, ""

    def trip(self, reason: str, now_ms: int) -> None:
        self.latch_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.latch_path.exists():
            self.latch_path.write_text(json.dumps({"reason": reason, "ts_ms": now_ms}))
        self.flatten_requested = True

    def operator_reset(self, token: str) -> None:
        """Explicit human action. The token must equal the latch timestamp, which forces the
        operator to actually read the latch file before clearing it."""
        if self.kill_path.exists():
            raise PermissionError("remove the KILL file first")
        if self.latch_path.exists():
            if str(json.loads(self.latch_path.read_text())["ts_ms"]) != token:
                raise PermissionError("reset token does not match latch")
            self.latch_path.unlink()
        self.flatten_requested = False

    # ---- portfolio-level checks (every snapshot, not just on orders) -----
    def roll_day(self, p: Portfolio, equity: float, now_ms: int) -> None:
        day = now_ms // DAY_MS
        if day != p.day_utc:
            p.day_utc, p.day_start_equity = day, equity
        p.peak_equity = max(p.peak_equity, equity)

    def drawdown(self, p: Portfolio, equity: float) -> float:
        return (p.peak_equity - equity) / p.peak_equity if p.peak_equity > 0 else 0.0

    def daily_loss(self, p: Portfolio, equity: float) -> float:
        return max(0.0, 1 - equity / p.day_start_equity) if p.day_start_equity > 0 else 0.0

    def monitor(self, p: Portfolio, equity: float, now_ms: int) -> None:
        self.roll_day(p, equity, now_ms)
        dd = self.drawdown(p, equity)
        if dd >= self.lim.max_drawdown_frac:
            self.trip(f"max drawdown {dd:.2%} >= {self.lim.max_drawdown_frac:.0%}", now_ms)

    # ---- per-order check -------------------------------------------------
    def check(self, intent: OrderIntent, p: Portfolio, snap: Snapshot, marks: dict[str, float],
              now_ms: int | None = None) -> RiskVerdict:
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        reasons: list[str] = []
        equity = p.equity(marks)
        if equity <= 0:
            return RiskVerdict(False, 0.0, ("non-positive equity",))
        self.monitor(p, equity, now_ms)

        pos = p.positions.get(intent.symbol)
        cur = pos.qty if pos else 0.0
        signed = intent.qty if intent.side == "buy" else -intent.qty
        is_reducing = cur != 0 and (signed * cur < 0) and abs(signed) <= abs(cur) + 1e-12

        if intent.qty <= 0 or intent.side not in ("buy", "sell"):
            return RiskVerdict(False, 0.0, ("malformed intent",))
        if intent.reduce_only and not is_reducing:
            return RiskVerdict(False, 0.0, ("reduce_only intent would increase or flip exposure",))
        if cur != 0 and signed * cur < 0 and not is_reducing:
            return RiskVerdict(False, 0.0, ("position flip refused: exit first",))

        # Rate limit applies to everything.
        while self._order_times and self._order_times[0] < now_ms - 60_000:
            self._order_times.popleft()
        if len(self._order_times) >= self.lim.max_orders_per_minute:
            return RiskVerdict(False, 0.0, ("order rate limit",))

        if is_reducing:
            self._order_times.append(now_ms)
            return RiskVerdict(True, intent.qty, ("reducing",))

        # ---- everything below adds risk ----
        k, why = self.killed()
        if k:
            return RiskVerdict(False, 0.0, (why,))
        for sym, a, b, label in self.blackouts:
            if sym in ("*", intent.symbol) and a <= now_ms <= b:
                return RiskVerdict(False, 0.0, (f"event blackout: {label}",))
        if self.daily_loss(p, equity) >= self.lim.max_daily_loss_frac:
            return RiskVerdict(False, 0.0, ("daily loss limit: reduce-only until UTC roll",))
        if snap.book_age_ms > self.lim.max_book_age_ms:
            return RiskVerdict(False, 0.0, (f"stale book {snap.book_age_ms}ms",))
        if snap.spread_bps > self.lim.max_spread_bps:
            return RiskVerdict(False, 0.0, (f"spread {snap.spread_bps:.1f}bps too wide",))

        px = snap.mid
        qty = intent.qty
        # per-order notional cap
        max_order_qty = self.lim.max_order_notional_frac * equity / px
        if qty > max_order_qty:
            qty, _ = max_order_qty, reasons.append("clipped: order notional")
        # per-symbol position cap
        max_pos_qty = self.lim.max_position_frac * equity / px
        room = max_pos_qty - abs(cur + (qty if intent.side == "buy" else -qty)) + qty
        if room < qty:
            qty = max(0.0, room)
            reasons.append("clipped: position cap")
        # gross leverage cap
        gross_after = p.gross_notional(marks) + qty * px
        cap = self.lim.max_gross_leverage * equity
        if gross_after > cap:
            qty = max(0.0, qty - (gross_after - cap) / px)
            reasons.append("clipped: gross leverage")
        if qty * px < 1e-6 * equity:
            return RiskVerdict(False, 0.0, tuple(reasons) or ("size clipped to zero",))
        self._order_times.append(now_ms)
        return RiskVerdict(True, qty, tuple(reasons) or ("ok",))
