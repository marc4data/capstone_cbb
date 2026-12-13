"""The API budget guard (OP-02, OP-03). CBBD Tier 3: 75,000 calls a month, shared with football."""
from __future__ import annotations


class BudgetExceeded(Exception):
    def __init__(self, rule: str, message: str):
        super().__init__(message)
        self.rule = rule


class BudgetGuard:
    """Decides, from month-to-date counts, whether a call may be made.

    `count(callers)` returns the month-to-date number of calls, for all callers when `callers`
    is None, otherwise for the named callers. `alert(message)` is called on each live step.
    """

    def __init__(self, count, cfg: dict, alert=None):
        self._count = count
        self.monthly_limit = cfg["monthly_limit"]
        self.backfill_ceiling = cfg["backfill_ceiling"]
        self.live_cap = cfg["live_monthly_cap"]
        self.step_down_at = cfg["live_step_down_at"]
        self._alert = alert or (lambda message: None)
        self._live_state = "normal"

    def check(self, caller: str) -> None:
        """Raise BudgetExceeded unless one more call by `caller` is allowed."""
        total = self._count(None)
        if total + 1 > self.monthly_limit:
            raise BudgetExceeded("monthly_limit", f"{total} calls this month, limit {self.monthly_limit}")
        if caller == "backfill" and total + 1 > self.backfill_ceiling:
            raise BudgetExceeded(
                "backfill_ceiling",
                f"{total} calls this month would pass the backfill ceiling {self.backfill_ceiling}",
            )
        if caller == "live" and self._count(("live",)) + 1 > self.live_cap:
            raise BudgetExceeded("live_cap", f"live polling reached its monthly cap {self.live_cap}")

    def live_tier(self, requested: str) -> str:
        """The tier live polling may use: 'high' steps down to 'low' at 80% of the cap, 'stop' at 100%."""
        used = self._count(("live",))
        share = used / self.live_cap
        if share >= 1:
            state, tier = "stopped", "stop"
        elif share >= self.step_down_at and requested == "high":
            state, tier = "stepped_down", "low"
        else:
            state, tier = ("stepped_down" if share >= self.step_down_at else "normal"), requested
        if state != self._live_state:
            self._live_state = state
            if state != "normal":
                self._alert(f"live polling {state}: {used} of {self.live_cap} monthly live calls used")
        return tier
