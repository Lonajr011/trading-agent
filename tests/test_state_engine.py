import pytest

from agent.state_engine import MAX_PROMPT_TOKENS, CausalityError, StateEngine
from agent.types import ContextField, Trade

from conftest import T0, book, portfolio, trades


def engine_with(ts):
    e = StateEngine("BTC")
    for t in ts:
        e.on_trade(t)
    return e


def test_book_from_future_rejected():
    e = engine_with(trades())
    with pytest.raises(CausalityError):
        e.snapshot(book(ts=T0 + 1), T0, portfolio(), {"BTC": 60000})


def test_context_from_future_rejected():
    e = engine_with(trades())
    with pytest.raises(CausalityError):
        e.snapshot(book(), T0, portfolio(), {"BTC": 60000}, {"funding_8h": ContextField(0.0001, T0 + 5)})


def test_future_trades_do_not_leak():
    """A snapshot at T0 must be identical whether or not later trades have been ingested."""
    past = trades(n=360)  # ends before T0
    future = [Trade(T0 + 1000 * k, 99_999.0, 50.0, "buy") for k in range(1, 50)]
    a = engine_with(past).snapshot(book(), T0, portfolio(), {"BTC": 60000})
    b = engine_with(past + future).snapshot(book(), T0, portfolio(), {"BTC": 60000})
    assert a.to_prompt() == b.to_prompt()


def test_malformed_trade_dropped_not_raised():
    e = StateEngine("BTC")
    assert not e.on_trade(Trade(T0, 1.0, 0.0, "buy"))
    assert e.rejected_malformed == 1


def test_out_of_order_trades_rejected():
    e = StateEngine("BTC")
    assert e.on_trade(Trade(T0, 1.0, 1.0, "buy"))
    assert not e.on_trade(Trade(T0 - 1, 1.0, 1.0, "buy"))
    assert e.rejected_out_of_order == 1


def test_snapshot_under_token_budget_with_full_context():
    e = engine_with(trades(drift=1e-5))
    ctx = {k: ContextField(-123456.789, T0 - 1) for k in
           ("funding_8h", "oi_chg_24h", "btc_dom", "stable_supply_chg_7d", "hours_to_event", "etf_flow_1d_usd_m")}
    s = e.snapshot(book(), T0, portfolio(), {"BTC": 60000}, ctx)
    text = s.to_prompt()
    assert len(text) / 2.5 < MAX_PROMPT_TOKENS


def test_numbers_computed_in_code():
    e = engine_with(trades(n=360, drift=1e-5))
    s = e.snapshot(book(mid=60000, spread_bps=4, bid_sz=3, ask_sz=1), T0, portfolio(), {"BTC": 60000})
    assert s.mid == pytest.approx(60000)
    assert s.spread_bps == pytest.approx(4, rel=1e-6)
    assert s.imbalance_5 == pytest.approx(0.5)
    assert s.ret_15m_bps > 0 and s.rv_15m_bps >= 0
    assert -1 <= s.flow_5m <= 1


def test_crossed_book_rejected():
    from agent.types import BookLevel, OrderBook
    e = engine_with(trades())
    bad = OrderBook("BTC", T0, (BookLevel(100, 1),), (BookLevel(99, 1),))
    with pytest.raises(ValueError):
        e.snapshot(bad, T0, portfolio(), {"BTC": 100})


def test_warm_up_requires_15_minutes():
    e = StateEngine("BTC")
    e.on_trade(Trade(T0, 1.0, 1.0, "buy"))
    assert not e.warmed_up(T0 + 14 * 60_000)
    assert e.warmed_up(T0 + 15 * 60_000)
