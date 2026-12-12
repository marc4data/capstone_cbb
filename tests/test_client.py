"""CbbdClient: every call logged (OP-01), budget enforced (OP-02/03), retries (OP-04)."""
import pytest
import requests

from cbb.api import ApiError, BudgetExceeded, BudgetGuard, CbbdClient, InMemoryCallLog


class Resp:
    def __init__(self, status, body=None, headers=None, text=""):
        self.status_code, self._body, self.headers, self.text = status, body, headers or {}, text

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params, headers))
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def make(cfg, *outcomes, count=None):
    log, sleeps = InMemoryCallLog(), []
    guard = BudgetGuard(count or (lambda callers: log.month_to_date(callers)), cfg["budget"])
    session = FakeSession(*outcomes)
    client = CbbdClient("SECRET-KEY", "https://example.test/", log, guard, cfg["api"],
                        session=session, sleep=sleeps.append, rng=lambda: 0.0)
    return client, log, session, sleeps


def test_success_is_logged(cfg):
    client, log, session, _ = make(cfg, Resp(200, [{"id": 1}]))
    assert client.get("games", {"season": 2025}, "adhoc", "run-1") == [{"id": 1}]
    assert [(r.endpoint, r.status, r.caller, r.run_id) for r in log.records] == [("games", 200, "adhoc", "run-1")]
    assert session.calls[0][0] == "https://example.test/games"


def test_429_waits_retry_after_then_succeeds(cfg):
    client, log, _, sleeps = make(cfg, Resp(429, headers={"Retry-After": "9"}), Resp(200, []))
    client.get("games", None, "daily", "run-1")
    assert sleeps == [9.0]
    assert [r.status for r in log.records] == [429, 200]        # both attempts cost a call and are logged


def test_gives_up_after_five_attempts(cfg):
    client, log, session, sleeps = make(cfg, *[Resp(503)] * 7)
    with pytest.raises(ApiError) as err:
        client.get("games", None, "daily", "run-1")
    assert err.value.attempts == 5 and len(session.calls) == 5 and len(log.records) == 5
    assert len(sleeps) == 4          # waits between attempts only, never after the last one


def test_client_errors_are_not_retried(cfg):
    client, log, session, _ = make(cfg, Resp(404), Resp(200, []))
    with pytest.raises(ApiError):
        client.get("games", None, "daily", "run-1")
    assert len(session.calls) == 1


def test_network_error_is_retried_and_logged_without_status(cfg):
    client, log, _, _ = make(cfg, requests.ConnectionError("down"), Resp(200, []))
    client.get("games", None, "daily", "run-1")
    assert [r.status for r in log.records] == [None, 200]


def test_budget_block_happens_before_any_http_call(cfg):
    client, log, session, _ = make(cfg, Resp(200, []), count=lambda callers: cfg["budget"]["backfill_ceiling"])
    with pytest.raises(BudgetExceeded):
        client.get("plays", None, "backfill", "run-1")
    assert session.calls == [] and log.records == []


def test_retries_also_respect_the_budget(cfg):
    counts = iter([0, cfg["budget"]["monthly_limit"]])           # budget runs out between attempts
    client, log, session, _ = make(cfg, Resp(503), Resp(200, []), count=lambda callers: next(counts))
    with pytest.raises(BudgetExceeded):
        client.get("games", None, "daily", "run-1")
    assert len(session.calls) == 1


def test_secret_never_reaches_the_log(cfg):
    client, log, _, _ = make(cfg, Resp(200, []))
    client.get("games", {"season": 2025, "api_key": "SECRET-KEY"}, "adhoc", "run-1")
    assert "SECRET-KEY" not in repr(log.records) and "api_key" not in log.records[0].params


def test_client_error_carries_the_response_body_but_not_the_key(cfg):
    client, _, _, _ = make(cfg, Resp(400, text="season is required"))
    with pytest.raises(ApiError) as err:
        client.get("stats/x", None, "adhoc", "run-1")
    assert err.value.detail == "season is required" and "SECRET-KEY" not in str(err.value)
