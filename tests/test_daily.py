"""The daily-ingestion core: window, capped fetch, landing, run log, verification, Airflow helpers."""
import json
from datetime import date, timedelta

import pytest

from cbb.airflow_common import RUN_DS, parse_ds, query_tag, run_tag, tagged_connection
from cbb.api.windows import CapNotResolved, fetch_capped
from cbb.daily import extract
from cbb.daily.landing import LocalLanding
from cbb.daily.runlog import FileRunLog, SnowflakeRunLog
from cbb.daily.verify import AuditFailed, audit_dataset, verify_batch
from cbb.daily.window import bounds, daily_dates, forward_dates, season_of


# ---- window (FR-05) ---------------------------------------------------------------------------------
def test_daily_dates_is_the_run_date_plus_lookback_oldest_first():
    assert daily_dates("2026-12-11", 3) == [date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)]
    assert daily_dates("2026-03-01", 0) == [date(2026, 3, 1)]


def test_daily_dates_crosses_month_and_year():
    assert daily_dates("2027-01-01", 2)[0] == date(2026, 12, 30)


def test_daily_dates_rejects_bad_input():
    with pytest.raises(ValueError):
        daily_dates("12/11/2026", 3)
    with pytest.raises(ValueError):
        daily_dates("2026-12-11", -1)


def test_season_is_the_year_it_ends():
    assert season_of(date(2026, 3, 13)) == 2026 and season_of(date(2026, 11, 3)) == 2027 and season_of(date(2026, 6, 30)) == 2026


def test_bounds_end_is_the_day_after_the_last_date():
    assert bounds([date(2026, 12, 8), date(2026, 12, 11)]) == ("2026-12-08T00:00:00Z", "2026-12-12T00:00:00Z")


# ---- capped fetch -------------------------------------------------------------------------------------
class FakeApi:
    """Rows spread evenly in time; truncates to `cap` rows like the real API (ordered by date)."""

    def __init__(self, per_hour, cap):
        self.per_hour, self.cap, self.calls = per_hour, cap, []

    def __call__(self, start, end):
        from datetime import datetime, timezone
        f = "%Y-%m-%dT%H:%M:%SZ"
        a, b = (datetime.strptime(x, f).replace(tzinfo=timezone.utc) for x in (start, end))
        hours = int((b - a).total_seconds() // 3600)
        rows = [{"id": (a + timedelta(hours=h)).isoformat(), "n": i} for h in range(hours) for i in range(self.per_hour)]
        self.calls.append((start, end))
        return rows[: self.cap]


def test_capped_window_is_split_until_nothing_is_cut_off():
    api = FakeApi(per_hour=2, cap=100)                      # 7 days x 24 h x 2 = 336 rows available
    stats = {"calls": 0, "splits": 0}
    rows = fetch_capped(api, "2026-12-01T00:00:00Z", "2026-12-08T00:00:00Z", 100, stats=stats)
    assert len(rows) == 336 and len({r["id"] + str(r["n"]) for r in rows}) == 336
    assert stats["splits"] >= 2 and stats["calls"] == len(api.calls)


def test_uncapped_window_is_one_call():
    api = FakeApi(per_hour=1, cap=1000)
    assert len(fetch_capped(api, "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z", 1000)) == 24 and len(api.calls) == 1


def test_cap_that_cannot_be_resolved_raises_instead_of_returning_a_truncated_batch():
    api = FakeApi(per_hour=500, cap=100)                    # one hour alone holds more than the cap
    with pytest.raises(CapNotResolved):
        fetch_capped(api, "2026-12-01T00:00:00Z", "2026-12-01T06:00:00Z", 100)


# ---- landing (idempotent) -----------------------------------------------------------------------------
def test_landing_rerun_replaces_not_appends(tmp_path):
    land = LocalLanding(tmp_path)
    land.write("games", "2026-12-11", "window", "games", {}, [{"id": 1}, {"id": 2}], "r1")
    land.write("games", "2026-12-11", "window", "games", {}, [{"id": 1}, {"id": 2}], "r2")
    assert [r["id"] for r in land.read("games", "2026-12-11")] == [1, 2]


def test_landing_rows_carry_the_fr02_columns(tmp_path):
    land = LocalLanding(tmp_path)
    info = land.write("games", "2026-12-11", "w", "games", {"season": 2027}, [{"id": 1}], "run-9", tag='{"dag":"x"}')
    import gzip
    row = json.loads(gzip.open(info["path"], "rt").readline())
    assert {"_loaded_at_utc", "_run_id", "_source_endpoint", "_request_params", "record"} <= set(row) and row["_run_id"] == "run-9"


# ---- run log (OP-22) ------------------------------------------------------------------------------------
def test_file_run_log_rerun_leaves_one_row_per_interval(tmp_path):
    log = FileRunLog(tmp_path / "runs.json")
    log.record("cbb_daily", "2026-12-11", "2026-12-11T00:00:00Z", "run-a", {"games": 5})
    log.record("cbb_daily", "2026-12-11", "2026-12-11T00:00:00Z", "run-b", {"games": 6})
    log.record("cbb_daily", "2026-12-12", "2026-12-12T00:00:00Z", "run-c", {"games": 7})
    rows = json.loads((tmp_path / "runs.json").read_text())
    assert len(rows) == 2 and [r["airflow_run_id"] for r in rows if r["ds"] == "2026-12-11"] == ["run-b"]


class SqlRecorder:
    def __init__(self, fail_on=None):
        self.sql, self.fail_on = [], fail_on

    def cursor(self):
        return self

    def execute(self, sql, args=()):
        if self.fail_on and sql.startswith(self.fail_on):
            raise RuntimeError("boom")
        self.sql.append(sql.split()[0])


def test_snowflake_run_log_is_delete_then_insert_in_one_transaction():
    conn = SqlRecorder()
    SnowflakeRunLog(conn, "DB", "OPS").record("cbb_daily", "2026-12-11", "2026-12-11T00:00:00Z", "r", {"a": 1})
    assert conn.sql == ["begin", "delete", "insert", "commit"]


def test_snowflake_run_log_rolls_back_when_the_insert_fails():
    conn = SqlRecorder(fail_on="insert")
    with pytest.raises(RuntimeError):
        SnowflakeRunLog(conn, "DB", "OPS").record("cbb_daily", "2026-12-11", "2026-12-11T00:00:00Z", "r", {})
    assert conn.sql == ["begin", "delete", "rollback"]


# ---- Airflow helpers (OP-20, OP-24) -----------------------------------------------------------------------
def test_run_ds_template_falls_back_to_the_queue_date_for_manual_runs():
    assert "dag_run.run_after" in RUN_DS and RUN_DS.startswith("{{ ds if ds is defined")


def test_parse_ds_rejects_garbage():
    assert parse_ds("2026-12-11") == date(2026, 12, 11)
    with pytest.raises(ValueError):
        parse_ds("{{ ds }}")


def test_query_tag_strips_characters_that_could_break_the_sql_literal():
    tag = json.loads(query_tag(dag="cbb_daily", task="x'; drop table t; --", ds="2026-12-11", run="manual__2026"))
    assert "'" not in json.dumps(tag) and tag["dag"] == "cbb_daily"


def test_tagged_connection_sets_the_tag_before_any_other_statement():
    conn = SqlRecorder()
    conn.__enter__ = lambda s: s
    conn.__exit__ = lambda s, *a: False
    seen = []
    conn.execute = lambda sql, args=(): seen.append(sql)
    class Ctx:
        def __enter__(self): return conn
        def __exit__(self, *a): return False
    with tagged_connection(lambda: Ctx(), dag="cbb_daily", task="t", ds="2026-12-11", run="r") as c:
        c.cursor().execute("select 1")
    assert seen[0].startswith("ALTER SESSION SET QUERY_TAG") and seen[1] == "select 1"
    assert json.loads(seen[0].split("'")[1]) == json.loads(run_tag("cbb_daily", "t", "2026-12-11", "r"))


def test_tagged_connection_refuses_an_invalid_date_before_connecting():
    def connect():
        raise AssertionError("must not connect")
    with pytest.raises(ValueError):
        with tagged_connection(connect, dag="d", task="t", ds="not-a-date", run="r"):
            pass


# ---- extraction summaries and the API tag (OP-21, OP-26) -------------------------------------------------
class FakeClient:
    def __init__(self, data):
        self.data, self.calls = data, []

    def get(self, endpoint, params, caller, run_id, tag=""):
        self.calls.append((endpoint, params, caller, run_id, tag))
        return self.data(endpoint, params)


def test_extract_per_date_makes_one_call_per_day_tags_every_call_and_returns_only_counts(tmp_path):
    client = FakeClient(lambda e, p: [{"id": 1}, {"id": 2}])
    dates = daily_dates("2026-12-11", 3)
    out = extract.extract_per_date({"dataset": "plays_date", "endpoint": "plays/date"}, dates,
                                   client=client, landing=LocalLanding(tmp_path), ds="2026-12-11", run_id="r", tag="TAG")
    assert out["calls"] == 4 and out["rows"] == 8 and len(client.calls) == 4
    assert all(c[2] == "daily" and c[4] == "TAG" for c in client.calls)
    assert all(not isinstance(v, list) or all(isinstance(x, str) for x in v) for v in out.values())   # no row data in the summary


def test_extract_windowed_splits_when_capped(tmp_path):
    api = FakeApi(per_hour=2, cap=100)
    client = FakeClient(lambda e, p: api(p["startDateRange"], p["endDateRange"]))
    out = extract.extract_windowed({"dataset": "games", "endpoint": "games", "cap": 100}, daily_dates("2026-12-11", 3),
                                   client=client, landing=LocalLanding(tmp_path), ds="2026-12-11", run_id="r", tag="T")
    assert out["rows"] == 4 * 24 * 2 and out["splits"] >= 1


def test_forward_dates_are_the_days_after_the_run_date():
    assert forward_dates("2026-12-30", 3) == [date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)]
    assert forward_dates("2026-12-11", 0) == []


def test_forward_items_cover_the_upcoming_days_and_box_scores_do_not(tmp_path):
    seen = []
    client = FakeClient(lambda e, p: seen.append((p["startDateRange"], p["endDateRange"])) or [])
    past, ahead = daily_dates("2026-12-11", 3), forward_dates("2026-12-11", 7)
    kw = dict(client=client, landing=LocalLanding(tmp_path), ds="2026-12-11", run_id="r", tag="T", forward=ahead)
    extract.extract_windowed({"dataset": "games", "endpoint": "games", "cap": 100, "forward": True}, past, **kw)
    extract.extract_windowed({"dataset": "games_teams", "endpoint": "games/teams", "cap": 100}, past, **kw)
    assert seen == [("2026-12-08T00:00:00Z", "2026-12-19T00:00:00Z"), ("2026-12-08T00:00:00Z", "2026-12-12T00:00:00Z")]


def test_stage_all_gives_forward_datasets_the_longer_scope():
    from cbb.daily import publish
    item = {"dataset": "games", "forward": True}
    assert len(publish.dates_for(item, daily_dates("2026-12-11", 3), forward_dates("2026-12-11", 7))) == 11
    assert len(publish.dates_for({"dataset": "games_teams"}, daily_dates("2026-12-11", 3), forward_dates("2026-12-11", 7))) == 4


# ---- verification (FR-06 audit) --------------------------------------------------------------------------
def test_audit_counts_null_and_duplicate_keys():
    a = audit_dataset([{"id": 1}, {"id": 1}, {"id": None}], "id")
    assert a == {"rows": 3, "null_keys": 1, "duplicate_keys": 1}


CFG = {"windowed": [{"dataset": "games", "key": "id"}, {"dataset": "games_teams", "key": ["gameId", "teamId"]}],
       "per_date": [{"dataset": "plays_date", "key": "id"}], "season_wide": []}


def _land(tmp_path, games, teams, plays):
    land = LocalLanding(tmp_path)
    for name, rows in (("games", games), ("games_teams", teams), ("plays_date", plays)):
        land.write(name, "2026-12-11", "u", "e", {}, rows, "r")
    return land


def test_verify_passes_a_clean_batch(tmp_path):
    land = _land(tmp_path, [{"id": 1}], [{"gameId": 1, "teamId": 7}, {"gameId": 1, "teamId": 8}], [{"id": 10}])
    assert verify_batch(land, "2026-12-11", CFG)["failed"] == 0


def test_verify_fails_on_duplicate_keys(tmp_path):
    land = _land(tmp_path, [{"id": 1}, {"id": 1}], [{"gameId": 1, "teamId": 7}], [{"id": 10}])
    with pytest.raises(AuditFailed, match="duplicate"):
        verify_batch(land, "2026-12-11", CFG)


def test_verify_fails_when_games_exist_but_box_scores_do_not(tmp_path):
    land = _land(tmp_path, [{"id": 1}], [], [{"id": 10}])
    with pytest.raises(AuditFailed, match="games_teams is empty"):
        verify_batch(land, "2026-12-11", CFG)


def test_verify_accepts_a_day_with_no_games_at_all(tmp_path):
    assert verify_batch(_land(tmp_path, [], [], []), "2026-12-11", CFG)["failed"] == 0


def test_same_play_in_two_date_files_is_reported_not_failed(tmp_path):
    land = LocalLanding(tmp_path)
    for name, rows in (("games", [{"id": 1}]), ("games_teams", [{"gameId": 1, "teamId": 7}])):
        land.write(name, "2026-12-11", "u", "e", {}, rows, "r")
    land.write("plays_date", "2026-12-11", "2026-12-07", "e", {}, [{"id": 10}, {"id": 11}], "r")
    land.write("plays_date", "2026-12-11", "2026-12-08", "e", {}, [{"id": 11}, {"id": 12}], "r")   # id 11 returned for both dates
    out = verify_batch(land, "2026-12-11", CFG)
    assert out["datasets"]["plays_date"]["cross_file_duplicates"] == 1 and out["datasets"]["plays_date"]["duplicate_keys"] == 0


def test_duplicate_play_inside_one_date_file_still_fails(tmp_path):
    land = LocalLanding(tmp_path)
    for name, rows in (("games", [{"id": 1}]), ("games_teams", [{"gameId": 1, "teamId": 7}])):
        land.write(name, "2026-12-11", "u", "e", {}, rows, "r")
    land.write("plays_date", "2026-12-11", "2026-12-07", "e", {}, [{"id": 10}, {"id": 10}], "r")
    with pytest.raises(AuditFailed, match="duplicate"):
        verify_batch(land, "2026-12-11", CFG)


# ---- SQL identifiers (OP-25) ------------------------------------------------------------------------
def test_identifier_validation_blocks_injection():
    from cbb.queries import ident
    assert ident("student_malex_cbb_ops") == "STUDENT_MALEX_CBB_OPS"
    for bad in ("x; drop table t", "a.b", "", "1abc", "ops schema", "x'--"):
        with pytest.raises(ValueError):
            ident(bad)


def test_setup_statements_create_only_the_named_schemas_and_tables():
    from cbb.queries import setup_statements
    stmts = setup_statements("BOOTCAMP", "STUDENT_MALEX_CBB_OPS", "STUDENT_MALEX_CBB_RAW")
    assert all("if not exists" in s for s in stmts)
    assert all(s.lstrip().startswith("create ") or ("add column if not exists" in s and s.startswith("alter table ")) for s in stmts)
    assert not any(w in " ".join(stmts).lower() for w in ("drop ", "replace ", "truncate", "delete "))


# ---- runtime and the shared-pool check --------------------------------------------------------------------
def test_pool_check_refuses_when_the_shared_pool_is_nearly_empty(cfg):
    from cbb.runtime import check_pool

    class C:
        def __init__(self, left): self.left = left
        def pool(self): return {"remainingCalls": self.left, "usedCalls": 1, "monthlyLimit": 75000}
    assert check_pool(C(50000), cfg)["remaining"] == 50000
    with pytest.raises(RuntimeError, match="shared pool"):
        check_pool(C(cfg["budget"]["pool_reserve"] - 1), cfg)


def test_runtime_rejects_an_unknown_backend(cfg):
    from cbb import runtime
    with pytest.raises(ValueError, match="CBB_BACKEND"):
        with runtime.services(dag="d", task="t", ds="2026-12-11", run="r", backend="oracle", cfg=cfg,
                              env={"CBBD_API_KEY": "k", "CBBD_BASE_URL": "http://x"}):
            pass


def test_local_backend_needs_no_snowflake(cfg, tmp_path):
    from cbb import runtime
    env = {"CBBD_API_KEY": "k", "CBBD_BASE_URL": "http://x", "CBB_DATA_DIR": str(tmp_path), "CBB_LOG_DIR": str(tmp_path)}
    with runtime.services(dag="d", task="t", ds="2026-12-11", run="r", backend="local", cfg=cfg, env=env) as svc:
        svc.run_log.record("d", "2026-12-11", "2026-12-11T00:00:00Z", "r", {})
    assert (tmp_path / "ops" / "pipeline_run_log.json").exists()


# ---- publish orchestration (FR-06) -----------------------------------------------------------------------
def _stage_two(cat, n_media=1):
    from cbb.iceberg import datasets, wap
    from datetime import date
    for d in ("games", "games_media"):
        datasets.create_table(cat, f"cbb.{d}", d)
    env = lambda rec: {"_loaded_at_utc": "2026-12-11T10:00:00+00:00", "_run_id": "r", "_tag": "", "_source_endpoint": "e", "_request_params": "{}", "_unit": "u", "record": rec}
    game = lambda i: {"id": i, "gameId": i, "season": 2026, "startDate": "2026-12-10T19:00:00.000Z", "status": "final"}
    scope = datasets.dates_scope(date(2026, 12, 10), date(2026, 12, 11))
    return {"games": wap.stage(cat, "cbb.games", "games", "r1", [env(game(1)), env(game(2))], scope),
            "games_media": wap.stage(cat, "cbb.games_media", "games_media", "r1", [env(game(i)) for i in range(1, n_media + 1)], scope)}


def test_audit_all_drops_every_branch_when_one_audit_fails(tmp_path):
    from pyiceberg.catalog.sql import SqlCatalog
    from cbb.daily import publish
    from cbb.iceberg import wap
    cat = SqlCatalog("t", uri=f"sqlite:///{tmp_path}/c.db", warehouse=f"file://{tmp_path}/wh")
    cat.create_namespace("cbb")
    staged = _stage_two(cat)
    staged["games_media"]["rows"] = 99                         # corrupt the expectation: audit of games_media must fail
    with pytest.raises(wap.AuditFailed):
        publish.audit_all(cat, staged)
    for d, s in staged.items():                                # nothing published, every branch dropped
        t = cat.load_table(s["target"])
        assert wap._head(t) == s["base_id"] and wap._head(t, s["branch"]) is None


# ---- Snowflake refresh after publish (FR-01) -------------------------------------------------------------
def _two_staged(tmp_path):
    from pyiceberg.catalog.sql import SqlCatalog
    from cbb.iceberg import wap
    cat = SqlCatalog("t", uri=f"sqlite:///{tmp_path}/c.db", warehouse=f"file://{tmp_path}/wh")
    cat.create_namespace("cbb")
    return cat, _stage_two(cat, n_media=2)


def test_publish_all_refreshes_every_table_after_main_moved(tmp_path):
    from cbb.daily import publish
    from cbb.iceberg import wap
    cat, staged = _two_staged(tmp_path)
    seen = []

    def refresh(target):                                        # by now main must already point at the audited snapshot
        t = cat.load_table(target)
        seen.append((target, wap._head(t) == next(s["snapshot_id"] for s in staged.values() if s["target"] == target)))
    publish.publish_all(cat, staged, refresh)
    assert sorted(seen) == [("cbb.games", True), ("cbb.games_media", True)]


def test_publish_all_fails_loudly_when_the_refresh_fails(tmp_path):
    from cbb.daily import publish
    cat, staged = _two_staged(tmp_path)

    def refresh(target):
        raise RuntimeError("snowflake is down")
    with pytest.raises(RuntimeError, match="published to main but the Snowflake refresh failed.*snowflake is down"):
        publish.publish_all(cat, staged, refresh)
    publish.publish_all(cat, staged, lambda t: None)            # a rerun is safe once Snowflake is back


def test_refresh_sql_and_names():
    from cbb import queries
    assert queries.refresh_iceberg("day1_glue", "malex_cbb", "raw_games") == 'alter iceberg table DAY1_GLUE."malex_cbb"."raw_games" refresh'
    for bad in ('x"; drop table y; --', "Upper", "a b", ""):
        with pytest.raises(ValueError):
            queries.iceberg_fqn("db", bad, "t")
        with pytest.raises(ValueError):
            queries.iceberg_fqn("db", "ns", bad)


def test_raw_table_ddl_comes_from_the_pyiceberg_schema():
    from cbb.iceberg import datasets, ddl
    sql = ddl.create_statement("DAY1_GLUE", "malex_cbb", "raw_games", "games")
    for f in datasets.fields("games"):
        assert f'"{f.name}"' in sql
    assert '"season" INT,' in sql and '"game_date" DATE,' in sql and '"game_id" BIGINT,' in sql
    assert '"_tag" STRING,' in sql and "TIMESTAMP_NTZ(6) NOT NULL" in sql
    assert sql.endswith('partition by ("season", "game_date")') and sql.startswith("create iceberg table if not exists")
    assert ddl.create_statement("D", "n", "raw_rankings", "rankings").endswith('partition by ("season", "week")')
    assert "partition" not in ddl.create_statement("D", "n", "raw_conferences", "conferences")


def test_refresh_session_backends(monkeypatch):
    from cbb import runtime
    with runtime.refresh_session(dag="d", task="t", ds="2026-12-11", run="r", backend="local") as r:
        assert r is None
    with pytest.raises(ValueError):
        with runtime.refresh_session(dag="d", task="t", ds="2026-12-11", run="r", backend="nope"):
            pass
    statements = []

    class Cur:
        def execute(self, sql): statements.append(sql)

    class Conn:
        def cursor(self): return Cur()

    from contextlib import contextmanager

    @contextmanager
    def connect():
        yield Conn()
    with runtime.refresh_session(dag="d", task="t", ds="2026-12-11", run="r", backend="snowflake",
                                 env={"GLUE_ICEBERG_DATABASE": "DAY1_GLUE"}, connect=connect) as refresh:
        refresh("malex_cbb.raw_games")
    assert statements[0].startswith("ALTER SESSION SET QUERY_TAG")               # tagged before anything else (OP-20)
    assert statements[1] == 'alter iceberg table DAY1_GLUE."malex_cbb"."raw_games" refresh'


def test_a_failed_row_is_replaced_by_a_later_success(tmp_path):
    import json
    from cbb.daily.runlog import FileRunLog
    log = FileRunLog(tmp_path / "runs.json")
    log.record("cbb_daily", "2026-12-17", "2026-12-17T00:00:00Z", "r1", {}, status="failed", failed_task="dbt.dbt_test", error="boom")
    log.record("cbb_daily", "2026-12-17", "2026-12-17T00:00:00Z", "r1", {"games": 5})
    rows = json.loads((tmp_path / "runs.json").read_text())
    assert [(r["status"], r["failed_task"]) for r in rows] == [("success", None)]
