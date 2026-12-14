"""FR-04: the bulk loader is resumable and idempotent, collapses repeats, skips empty files, and audits every unit."""
import gzip
import json

import pytest
from pyiceberg.catalog.sql import SqlCatalog

from cbb.iceberg import datasets, wap
from cbb.load import raw_loader

TAG = {"dag": "cbb_backfill", "task": "load_raw", "ds": "2026-01-13", "run": "t"}


def put(root, dataset, name, records):
    d = root / dataset
    d.mkdir(parents=True, exist_ok=True)
    with gzip.open(d / name, "wt") as fh:
        for r in records:
            fh.write(json.dumps({"_loaded_at_utc": "2026-01-12T06:00:00+00:00", "_run_id": "pull", "_source_endpoint": dataset,
                                 "_request_params": json.dumps({"season": 2026}), "record": r}) + "\n")


@pytest.fixture
def raw(tmp_path):
    root = tmp_path / "raw"
    g = lambda i, day, st="final": {"id": i, "season": 2026, "startDate": f"{day}T19:00:00.000Z", "status": st}
    p = lambda i, day, gid: {"id": i, "gameId": gid, "season": 2026, "gameStartDate": f"{day}T19:00:00.000Z"}
    put(root, "games", "season2026_2026-01-01T00_2026-01-31T00.jsonl.gz", [g(1, "2026-01-10"), g(2, "2026-01-11"), g(3, "2026-01-12", "scheduled")])
    put(root, "plays_date", "2026-01-10.jsonl.gz", [p(1, "2026-01-10", 1), p(2, "2026-01-10", 1)])
    put(root, "plays_date", "2026-01-11.jsonl.gz", [p(2, "2026-01-10", 1), p(3, "2026-01-11", 2)])   # play 2 comes back (repeat)
    put(root, "plays_date", "2026-01-13.jsonl.gz", [])                                                # a zero-row future file
    put(root, "conferences", "all.jsonl.gz", [{"id": 1}, {"id": 2}])
    return root


@pytest.fixture
def env(tmp_path):
    cat = SqlCatalog("t", uri=f"sqlite:///{tmp_path}/c.db", warehouse=f"file://{tmp_path}/wh")
    cat.create_namespace("cbb")
    for d in ("games", "plays_date", "conferences"):
        datasets.create_table(cat, f"cbb.{d}", d)
    return cat


def go(cat, root, ck, refreshed, only=("games", "plays_date", "conferences")):
    return raw_loader.run(cat, ck, refreshed.append, lambda d: f"cbb.{d}", root, [2026], "run-1", TAG, list(only), log=lambda s: None)


def rows(cat, d):
    return cat.load_table(f"cbb.{d}").scan().to_arrow().num_rows


def test_load_collapses_repeats_skips_empty_files_and_refreshes_each_loaded_table(env, raw):
    ck, refreshed = raw_loader.MemoryCheckpoint(), []
    s = go(env, raw, ck, refreshed)
    assert (rows(env, "games"), rows(env, "plays_date"), rows(env, "conferences")) == (3, 3, 2)
    assert s["zero_row_files_skipped"] == 1 and s["collapsed"] == 1 and s["rows_loaded"] == 8
    assert sorted(refreshed) == ["cbb.conferences", "cbb.games", "cbb.plays_date"]
    assert s["dag"] == "cbb_backfill" and s["run"] == "t"                                          # OP-26 fields on the summary
    assert ("plays_date", "2026-01") in ck.done()


def test_a_rerun_loads_nothing_and_refreshes_nothing(env, raw):
    ck, refreshed = raw_loader.MemoryCheckpoint(), []
    go(env, raw, ck, refreshed)
    before = {d: wap._head(env.load_table(f"cbb.{d}")) for d in ("games", "plays_date", "conferences")}
    refreshed.clear()
    s = go(env, raw, ck, refreshed)
    assert s["units_loaded"] == 0 and s["rows_loaded"] == 0 and refreshed == []
    assert before == {d: wap._head(env.load_table(f"cbb.{d}")) for d in before}                   # no new snapshot either


def test_a_unit_that_is_repeated_replaces_itself(env, raw):
    ck = raw_loader.MemoryCheckpoint()
    go(env, raw, ck, [])
    go(env, raw, raw_loader.MemoryCheckpoint(), [])                                                # checkpoint lost: load again
    assert (rows(env, "games"), rows(env, "plays_date")) == (3, 3)


def test_a_failed_audit_loads_nothing_and_records_no_checkpoint(env, raw):
    put(raw, "games", "season2026_2026-01-01T00_2026-01-31T00.jsonl.gz",
        [{"season": 2026, "startDate": "2026-01-10T19:00:00.000Z", "status": "final"}])             # no game id
    ck = raw_loader.MemoryCheckpoint()
    with pytest.raises(wap.AuditFailed) as e:
        go(env, raw, ck, [], only=("games",))
    assert e.value.checks == ["null_key"] and ck.done() == set()
    t = env.load_table("cbb.games")
    assert list(t.refs()) == ["main"] and rows(env, "games") == 0


def test_plays_on_a_day_with_completed_games_are_required(env, raw):
    go(env, raw, raw_loader.MemoryCheckpoint(), [], only=("games",))
    (raw / "plays_date" / "2026-01-11.jsonl.gz").unlink()
    with pytest.raises(wap.AuditFailed) as e:
        go(env, raw, raw_loader.MemoryCheckpoint(), [], only=("plays_date",))
    assert e.value.checks == ["empty_game_day"]


def test_the_plan_names_every_unit_and_counts_empty_files(raw):
    units, info = raw_loader.plan_units(raw, "plays_date", [2026, 2027])
    assert [u["unit"] for u in units] == ["2026-01"] and info["zero_row_files"] == 1
    assert raw_loader.plan_units(raw, "games", [2026, 2027])[0][0]["unit"] == "season2026"
    with pytest.raises(ValueError):
        raw_loader.plan_units(raw, "draft_picks", [2026])
