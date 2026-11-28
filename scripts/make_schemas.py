"""Compile the research finalists into typed Jev schemas (schemas/<SYM>.json).
Thesis/invalidation text mirrors docs/RESEARCH.md. Risk fields here are per-asset CAPS that sit
under the global hard limits in config/limits.toml; they can only be tighter."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent.jev_schema import JevSchema

COMMON_CTX = ("funding_8h", "oi_chg_24h", "btc_dom", "stable_supply_chg_7d", "hours_to_event")

FINALISTS = [
    JevSchema(1, "BTC",
        thesis="Capitulation-fade: record Nov-2026 ETF outflows, flat/negative funding and a fully priced "
               "Dec-9 hike mean sellers are crowded. Long only on absorption (sell aggression without "
               "follow-through, bid refilling); short continuation allowed when flow and returns agree.",
        invalidation="Daily close below the late-Nov low with rising OI and positive funding (new shorts "
                     "not covering), or stablecoin supply contraction accelerating.",
        allowed_directions=("long", "short"), take_profit_bps=120, stop_loss_bps=60,
        max_hold_minutes=240, position_frac_cap=0.20, context_fields=COMMON_CTX + ("etf_flow_1d_usd_m",)),
    JevSchema(1, "ETH",
        thesis="Relative-value laggard: ETH/BTC near 0.028 with record staking share. Long only when ETH "
               "outperforms BTC intraday (r15 above BTC r15) with positive flow; otherwise neutral.",
        invalidation="ETH/BTC makes a new low on rising ETH ETF outflows; staking share rolls over.",
        allowed_directions=("long",), take_profit_bps=150, stop_loss_bps=75,
        max_hold_minutes=240, position_frac_cap=0.15, context_fields=COMMON_CTX + ("ethbtc_r15_bps",)),
    JevSchema(1, "HYPE",
        thesis="Cash-flow token: ~99% of perp fees route to Assistance Fund buybacks. Long dips that are "
               "absorbed when OI share is stable. Unlock days are blacked out in code.",
        invalidation="Monthly fee revenue down >40% from Q3 run-rate, OI share loss to competitors, or "
                     "team unlock tokens observed moving to exchanges.",
        allowed_directions=("long",), take_profit_bps=250, stop_loss_bps=120,
        max_hold_minutes=360, position_frac_cap=0.08, context_fields=COMMON_CTX + ("venue_oi_share",)),
    JevSchema(1, "SOL",
        thesis="Activity-to-value test: record app revenue and Q3 ETP inflows vs weak price. Trade only "
               "with confirmed flow; this is a momentum participation, not a value bet.",
        invalidation="ETP flows turn persistently negative and REV (fees+MEV to stakers) falls q/q.",
        allowed_directions=("long", "short"), take_profit_bps=200, stop_loss_bps=100,
        max_hold_minutes=240, position_frac_cap=0.10, context_fields=COMMON_CTX),
    JevSchema(1, "AAVE",
        thesis="Revenue-backed buybacks in a lending leader; deleveraging raises liquidation fees. Long "
               "only after liquidation cascades exhaust (high rv then compressing, flow flipping positive).",
        invalidation="Bad debt event, buyback paused by governance, or borrow demand collapse cutting revenue.",
        allowed_directions=("long",), take_profit_bps=250, stop_loss_bps=120,
        max_hold_minutes=360, position_frac_cap=0.06, context_fields=COMMON_CTX),
    JevSchema(1, "ENA",
        thesis="Short-bias: fee switch buybacks need USDe supply far above current levels while unlocks "
               "continue and negative funding compresses the yield that drives USDe demand.",
        invalidation="USDe supply re-expanding toward the buyback trigger, or funding turning persistently "
                     "positive (sUSDe yield recovering).",
        allowed_directions=("short",), take_profit_bps=300, stop_loss_bps=150,
        max_hold_minutes=360, position_frac_cap=0.05, context_fields=COMMON_CTX + ("usde_supply_chg_7d",)),
]

if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "schemas"
    for s in FINALISTS:
        (out / f"{s.symbol}.json").write_text(s.to_json())
        print("wrote", out / f"{s.symbol}.json")
