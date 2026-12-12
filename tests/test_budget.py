"""OP-02 and OP-03 with a mocked call count."""
import pytest

from cbb.api import BudgetExceeded, BudgetGuard


def guard(total=0, live=0, alerts=None):
    counts = {"total": total, "live": live}
    g = BudgetGuard(lambda callers: counts["live"] if callers == ("live",) else counts["total"],
                    CFG, alert=(alerts.append if alerts is not None else None))
    return g, counts


@pytest.fixture(autouse=True)
def _cfg(cfg):
    global CFG
    CFG = cfg["budget"]


def test_backfill_allowed_just_below_ceiling():
    guard(total=CFG["backfill_ceiling"] - 1)[0].check("backfill")


def test_backfill_stops_when_next_call_passes_ceiling():
    g, _ = guard(total=CFG["backfill_ceiling"])
    with pytest.raises(BudgetExceeded) as err:
        g.check("backfill")
    assert err.value.rule == "backfill_ceiling"


def test_ceiling_does_not_block_daily_or_live():
    g, _ = guard(total=CFG["backfill_ceiling"])
    g.check("daily")
    g.check("live")


def test_hard_limit_blocks_everyone():
    g, _ = guard(total=CFG["monthly_limit"])
    for caller in ("backfill", "daily", "live", "adhoc"):
        with pytest.raises(BudgetExceeded) as err:
            g.check(caller)
        assert err.value.rule == "monthly_limit"


def test_live_cap_blocks_only_live():
    g, _ = guard(total=20000, live=CFG["live_monthly_cap"])
    g.check("daily")
    with pytest.raises(BudgetExceeded) as err:
        g.check("live")
    assert err.value.rule == "live_cap"


def test_tier_steps_down_at_80_percent_and_stops_at_100():
    cap = CFG["live_monthly_cap"]
    alerts = []
    g, counts = guard(live=0, alerts=alerts)
    assert g.live_tier("high") == "high"
    counts["live"] = int(cap * 0.8) - 1
    assert g.live_tier("high") == "high"
    counts["live"] = int(cap * 0.8)
    assert g.live_tier("high") == "low"
    assert g.live_tier("low") == "low"
    counts["live"] = cap
    assert g.live_tier("high") == "stop"
    assert g.live_tier("low") == "stop"
    assert len(alerts) == 2 and "stepped_down" in alerts[0] and "stopped" in alerts[1]


def test_each_step_alerts_once():
    alerts = []
    g, counts = guard(live=int(CFG["live_monthly_cap"] * 0.9), alerts=alerts)
    for _ in range(5):
        g.live_tier("high")
    assert len(alerts) == 1
