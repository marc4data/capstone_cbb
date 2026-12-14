"""FR-06, FR-03: write-audit-publish against a real (local SQLite) Iceberg catalog, with the per-dataset schemas."""
from datetime import date

import pytest
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.expressions import And, EqualTo

from cbb.iceberg import datasets, wap


@pytest.fixture
def catalog(tmp_path):
    cat = SqlCatalog("t", uri=f"sqlite:///{tmp_path}/c.db", warehouse=f"file://{tmp_path}/wh")
    cat.create_namespace("cbb")
    for d in ("games", "plays_date", "rankings", "conferences"):
        datasets.create_table(cat, f"cbb.{d}", d)          # tests only: in production Snowflake creates the tables
    return cat


def env(record, loaded="2026-12-11T10:00:00+00:00", unit="u"):
    return {"_loaded_at_utc": loaded, "_run_id": "r", "_tag": "", "_source_endpoint": "e", "_request_params": "{}", "_unit": unit, "record": record}


def games(day, ids, status="final"):
    return [env({"id": i, "season": 2026, "startDate": f"{day}T19:00:00.000Z", "status": status}) for i in ids]


def plays(day, ids, game=1):
    return [env({"id": i, "gameId": game, "season": 2026, "gameStartDate": f"{day}T19:00:00.000Z"}) for i in ids]


def window(lo, hi):
    return datasets.dates_scope(date.fromisoformat(lo), date.fromisoformat(hi))


def rows_on_main(catalog, name, day=None):
    t = catalog.load_table(f"cbb.{name}")
    f = EqualTo("game_date", date.fromisoformat(day)) if day else None
    return (t.scan(row_filter=f) if f is not None else t.scan()).to_arrow().num_rows


def land(catalog, name, run, envelopes, scope, **kw):
    s = wap.stage(catalog, f"cbb.{name}", name, run, envelopes, scope)
    wap.audit(catalog, s, **kw)
    return wap.publish(catalog, s)


def test_stage_audit_publish_makes_the_rows_visible_on_main(catalog):
    s = wap.stage(catalog, "cbb.games", "games", "run-1", games("2026-12-10", range(5)), window("2026-12-10", "2026-12-11"))
    assert rows_on_main(catalog, "games") == 0                      # staged, not published: main still empty
    wap.audit(catalog, s)
    wap.publish(catalog, s)
    assert rows_on_main(catalog, "games", "2026-12-10") == 5


def test_a_rerun_replaces_its_window_and_leaves_other_dates_alone(catalog):
    land(catalog, "games", "a", games("2026-12-09", range(3)), window("2026-12-09", "2026-12-10"))
    land(catalog, "games", "b", games("2026-12-10", range(10, 15)), window("2026-12-10", "2026-12-11"))
    land(catalog, "games", "c", games("2026-12-10", range(20, 27)), window("2026-12-10", "2026-12-11"))
    assert rows_on_main(catalog, "games", "2026-12-10") == 7 and rows_on_main(catalog, "games", "2026-12-09") == 3


def test_staging_never_creates_a_table(catalog):
    with pytest.raises(wap.TableMissing, match="setup_snowflake.py"):
        wap.stage(catalog, "cbb.teams", "teams", "r", [], {"season": 2026})
    assert "teams" not in [t[1] for t in catalog.list_tables("cbb")]


def test_repeated_play_ids_collapse_to_the_latest_copy_and_rows_outside_the_window_are_dropped(catalog):
    old = plays("2026-12-10", [1, 2, 3])
    new = [env({**e["record"], "playText": "newer"}, loaded="2026-12-12T10:00:00+00:00") for e in plays("2026-12-10", [2])]
    stray = plays("2026-12-11", [9])                                  # belongs to the next day's load
    s = wap.stage(catalog, "cbb.plays_date", "plays_date", "r", old + new + stray, window("2026-12-10", "2026-12-11"))
    assert (s["rows"], s["collapsed"], s["outside_scope"]) == (3, 1, 1)
    wap.audit(catalog, s)
    wap.publish(catalog, s)
    rec = [r for r in catalog.load_table("cbb.plays_date").scan().to_arrow().to_pylist() if r["play_id"] == 2][0]
    assert "newer" in rec["record_json"]


def test_a_failed_audit_leaves_main_unchanged(catalog):
    land(catalog, "games", "a", games("2026-12-09", range(3)), window("2026-12-09", "2026-12-10"))
    before = wap._head(catalog.load_table("cbb.games"))
    bad = wap.stage(catalog, "cbb.games", "games", "b", games("2026-12-10", range(5)), window("2026-12-10", "2026-12-11"))
    with pytest.raises(wap.AuditFailed, match="expected 99") as e:
        wap.audit(catalog, bad, expected_rows=99)
    assert e.value.checks == ["row_count"]
    assert wap._head(catalog.load_table("cbb.games")) == before and rows_on_main(catalog, "games", "2026-12-10") == 0


def test_audit_names_a_duplicate_key(catalog):
    rows = games("2026-12-10", [1, 2, 3])
    # two rows with the same game id land because collapse is bypassed: write them straight to the branch
    s = wap.stage(catalog, "cbb.games", "games", "r", rows, window("2026-12-10", "2026-12-11"))
    t = catalog.load_table("cbb.games")
    extra = datasets.to_arrow("games", datasets.build_rows("games", games("2026-12-10", [2])))
    with t.transaction() as txn:
        txn.append(extra, branch=s["branch"])
    s2 = {**s, "snapshot_id": catalog.load_table("cbb.games").refs()[s["branch"]].snapshot_id, "rows": 4}
    with pytest.raises(wap.AuditFailed) as e:
        wap.audit(catalog, s2)
    assert e.value.checks == ["duplicate_key"]


def test_audit_names_a_null_key(catalog):
    s = wap.stage(catalog, "cbb.games", "games", "r", games("2026-12-10", [1, 2]) + [env({"season": 2026, "startDate": "2026-12-10T19:00:00.000Z", "status": "final"})],
                  window("2026-12-10", "2026-12-11"))
    with pytest.raises(wap.AuditFailed) as e:
        wap.audit(catalog, s)
    assert e.value.checks == ["null_key"]


def test_audit_names_an_empty_game_day_but_lets_a_day_without_completed_games_through(catalog):
    s = wap.stage(catalog, "cbb.plays_date", "plays_date", "r", plays("2026-12-10", [1, 2]), window("2026-12-10", "2026-12-13"))
    completed = {date(2026, 12, 10), date(2026, 12, 11)}             # 12-11 had completed games but no plays
    with pytest.raises(wap.AuditFailed, match="2026-12-11") as e:
        wap.audit(catalog, s, completed_dates=completed)
    assert e.value.checks == ["empty_game_day"]
    wap.audit(catalog, s, completed_dates={date(2026, 12, 10)})      # 12-12 has no completed games: zero rows is fine
    wap.audit(catalog, s)                                            # no coverage information: not checked


def test_completed_game_dates_come_from_the_games_table(catalog):
    land(catalog, "games", "a", games("2026-12-10", [1]) + games("2026-12-11", [2], status="scheduled"), window("2026-12-10", "2026-12-12"))
    assert wap.completed_game_dates(catalog, "cbb.games") == {date(2026, 12, 10)}
    assert wap.completed_game_dates(catalog, "cbb.nope") == set()


def test_season_and_reference_scopes_replace_the_whole_scope(catalog):
    rk = lambda wk, n: [env({"season": 2026, "week": wk, "pollType": "AP", "teamId": i}) for i in range(n)]
    land(catalog, "rankings", "a", rk(1, 3) + rk(2, 3), {"season": 2026})
    land(catalog, "rankings", "b", rk(1, 2), {"season": 2026})
    assert rows_on_main(catalog, "rankings") == 2
    land(catalog, "conferences", "a", [env({"id": 1}), env({"id": 2})], {"all": True})
    land(catalog, "conferences", "b", [env({"id": 1})], {"all": True})
    assert rows_on_main(catalog, "conferences") == 1


def test_scope_must_match_the_dataset(catalog):
    with pytest.raises(ValueError):
        wap.stage(catalog, "cbb.games", "games", "r", [], {"season": 2026})


def test_publish_refuses_when_main_moved_after_staging(catalog):
    a = wap.stage(catalog, "cbb.games", "games", "run-a", games("2026-12-10", [1]), window("2026-12-10", "2026-12-11"))
    b = wap.stage(catalog, "cbb.games", "games", "run-b", games("2026-12-11", [2]), window("2026-12-11", "2026-12-12"))
    wap.audit(catalog, a)
    wap.publish(catalog, a)
    with pytest.raises(RuntimeError, match="changed since staging"):
        wap.publish(catalog, b)


def test_publish_twice_is_harmless(catalog):
    s = wap.stage(catalog, "cbb.games", "games", "run-1", games("2026-12-10", [1]), window("2026-12-10", "2026-12-11"))
    wap.audit(catalog, s)
    wap.publish(catalog, s)
    assert wap.publish(catalog, s)["already"] is True


def test_staging_the_same_run_twice_reuses_the_branch(catalog):
    sc = window("2026-12-10", "2026-12-11")
    first = wap.stage(catalog, "cbb.games", "games", "run-1", games("2026-12-10", [1, 2]), sc)
    again = wap.stage(catalog, "cbb.games", "games", "run-1", games("2026-12-10", [1, 2]), sc)
    assert first["snapshot_id"] == again["snapshot_id"] and again["rows"] == 2


def test_abandon_removes_the_branch_and_stale_branches_can_be_dropped(catalog):
    s = wap.stage(catalog, "cbb.games", "games", "run-1", games("2026-12-10", [1]), window("2026-12-10", "2026-12-11"))
    wap.abandon(catalog, s)
    assert wap._head(catalog.load_table("cbb.games"), s["branch"]) is None
    wap.stage(catalog, "cbb.games", "games", "run-2", games("2026-12-10", [1]), window("2026-12-10", "2026-12-11"))
    assert len(wap.drop_stale_branches(catalog, "cbb.games")) == 1
    assert list(catalog.load_table("cbb.games").refs()) == ["main"]


def test_every_dataset_has_a_schema_a_partition_and_typed_keys():
    for name, s in datasets.SPECS.items():
        cols = {f.name for f in datasets.schema(name).fields}
        assert set(s.partition) <= cols and set(s.key) <= cols, name
        assert {"_loaded_at_utc", "_run_id", "_source_endpoint", "_request_params", "record_json"} <= cols, name
    assert datasets.spec("plays_date").partition == ("season", "game_date") and datasets.spec("rankings").partition == ("season", "week")


def test_completed_dates_outside_the_staged_window_are_not_required(catalog):
    s = wap.stage(catalog, "cbb.plays_date", "plays_date", "r", plays("2026-12-10", [1]), window("2026-12-10", "2026-12-11"))
    wap.audit(catalog, s, completed_dates={date(2026, 12, 10), date(2026, 12, 20), date(2026, 12, 9)})   # 12-09 and 12-20 are not this load's


def test_audit_all_takes_completed_dates_from_the_games_staged_in_the_same_batch(catalog):
    from cbb.daily import publish
    sc = window("2026-12-10", "2026-12-12")
    staged = {"games": wap.stage(catalog, "cbb.games", "games", "r", games("2026-12-10", [1]) + games("2026-12-11", [2]), sc),
              "plays_date": wap.stage(catalog, "cbb.plays_date", "plays_date", "r", plays("2026-12-10", [1]), sc)}
    with pytest.raises(wap.AuditFailed) as e:                      # games on main is empty: only the staged branch knows 12-11 was played
        publish.audit_all(catalog, staged)
    assert e.value.checks == ["empty_game_day"]
    assert wap._head(catalog.load_table("cbb.plays_date"), staged["plays_date"]["branch"]) is None      # abandoned


def test_a_transient_read_failure_is_retried_but_other_errors_and_the_last_failure_are_not():
    class Scan:
        def __init__(self, fails, exc=OSError("AWS Error INTERNAL_FAILURE during GetObject")):
            self.fails, self.exc, self.calls = fails, exc, 0

        def to_arrow(self):
            self.calls += 1
            if self.calls <= self.fails:
                raise self.exc
            return "table"
    waits = []
    s = Scan(2)
    assert wap.read_with_retry(s, sleep=waits.append) == "table" and s.calls == 3 and waits == [1, 2]
    s = Scan(9)
    with pytest.raises(OSError):
        wap.read_with_retry(s, tries=3, sleep=lambda n: None)
    assert s.calls == 3
    s = Scan(1, ValueError("bad"))
    with pytest.raises(ValueError):
        wap.read_with_retry(s, sleep=lambda n: None)
    assert s.calls == 1


def test_the_audit_and_the_completed_dates_reads_go_through_the_retry(catalog, monkeypatch):
    calls = []
    real = wap.read_with_retry
    monkeypatch.setattr(wap, "read_with_retry", lambda scan, *a, **k: calls.append(1) or real(scan, *a, **k))
    s = wap.stage(catalog, "cbb.games", "games", "r", games("2026-12-10", [1]), window("2026-12-10", "2026-12-11"))
    wap.audit(catalog, s)
    wap.publish(catalog, s)
    wap.completed_game_dates(catalog, "cbb.games")
    assert len(calls) == 2
