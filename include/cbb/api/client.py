"""The only way to call CBBD (CLAUDE.md rule 3). Every attempt is budget-checked and logged."""
from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

from .calllog import CallRecord, scrub_params
from .retry import RETRYABLE_STATUS, next_delay


def _detail(response) -> str:
    """A short piece of the error body, to explain a 4xx. Never includes request headers."""
    try:
        return (response.text or "")[:300] if response is not None else ""
    except Exception:  # noqa: BLE001
        return ""


class ApiError(Exception):
    def __init__(self, endpoint: str, status: int | None, attempts: int, detail: str = ""):
        super().__init__(f"CBBD {endpoint} failed with status {status} after {attempts} attempt(s)"
                         + (f": {detail}" if detail else ""))
        self.endpoint, self.status, self.attempts, self.detail = endpoint, status, attempts, detail


class CbbdClient:
    def __init__(self, api_key: str, base_url: str, call_log, guard, cfg: dict,
                 session=None, sleep=time.sleep, rng=None, clock=None):
        self._key = api_key
        self._base = base_url.rstrip("/")
        self._log, self._guard = call_log, guard
        self._timeout = cfg["timeout_s"]
        self._retries = cfg["retries"]
        self._session = session or requests.Session()
        self._sleep = sleep
        self._rng = rng
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def pool(self) -> dict:
        """The shared monthly allowance from GET /info. It consumes no calls, so it is not logged as a call."""
        resp = self._session.get(f"{self._base}/info", headers={"Authorization": f"Bearer {self._key}"}, timeout=self._timeout)
        if resp.status_code != 200:
            raise ApiError("info", resp.status_code, 1, _detail(resp))
        return resp.json()

    def get(self, endpoint: str, params: dict | None, caller: str, run_id: str, tag: str = ""):
        """GET `endpoint`, return the decoded JSON. Raises BudgetExceeded or ApiError."""
        url = f"{self._base}/{endpoint.lstrip('/')}"
        headers = {"Authorization": f"Bearer {self._key}", "Accept": "application/json"}
        max_attempts = self._retries["max_attempts"]
        status = None
        for attempt in range(1, max_attempts + 1):
            self._guard.check(caller)                       # every attempt costs a call
            started = time.monotonic()
            response, status = None, None
            try:
                response = self._session.get(url, params=params, headers=headers, timeout=self._timeout)
                status = response.status_code
            except requests.RequestException:
                pass                                        # logged below with status None
            self._log.record(CallRecord(
                called_at_utc=self._clock(), endpoint=endpoint, params=scrub_params(params),
                status=status, latency_ms=int((time.monotonic() - started) * 1000),
                run_id=run_id, caller=caller, tag=tag,
            ))
            if status is not None and 200 <= status < 300:
                return response.json()
            retryable = status is None or status in RETRYABLE_STATUS
            if not retryable or attempt == max_attempts:
                raise ApiError(endpoint, status, attempt, _detail(response))
            retry_after = response.headers.get("Retry-After") if response is not None else None
            kwargs = {"rng": self._rng} if self._rng else {}
            self._sleep(next_delay(attempt, status, retry_after, self._retries, **kwargs))
        raise ApiError(endpoint, status, max_attempts)      # unreachable, keeps type checkers calm
