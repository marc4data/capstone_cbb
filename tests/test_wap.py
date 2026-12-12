"""FR-06: write-audit-publish against a real (local SQLite) Iceberg catalog."""
import pytest
from pyiceberg.catalog.sql import SqlCatalog

from cbb.iceberg import wap


@pytest.fixture
def catalog(tmp_path):
    cat = SqlCatalog("t", uri=f"sqlite:///{tmp_path}/c.db", warehouse=f"file://{tmp_path}/wh")
    cat.create_namespace("cbb")
    return cat


def rows(n, tag="x"):
    return [{"_loaded_at_utc": "2026-12-11T10:00:00+00:00", "_run_id": "r", "_tag": tag, "_source_endpoint": "games",
             "_request_params": "{}", "_unit": "window", "record": {"id": i, "name": f"g{i}"}} for i in range(n)]


def scan_ds(catalog, ds):
    t = catalog.load_table("cbb.games")
    from pyiceberg.expressions import EqualTo
    return t.scan(row_filter=EqualTo("ds", ds)).to_arrow().num_rows


def test_stage_audit_publish_makes_the_rows_visible_on_main(catalog):
    s = wap.stage(catalog, "cbb.games", "2026-12-10", "run-1", rows(5))
    assert scan_ds(catalog, "2026-12-10") == 0                      # staged, not published: main still empty
    wap.audit(catalog, s)
    wap.publish(catalog, s)
    assert scan_ds(catalog, "2026-12-10") == 5


def test_a_rerun_of_a_date_replaces_it_and_leaves_other_dates_alone(catalog):
    for ds, run, n in (("2026-12-09", "run-a", 3), ("2026-12-10", "run-b", 5), ("2026-12-10", "run-c", 7)):
        s = wap.stage(catalog, "cbb.games", ds, run, rows(n))
        wap.audit(catalog, s)
        wap.publish(catalog, s)
    assert scan_ds(catalog, "2026-12-10") == 7 and scan_ds(catalog, "2026-12-09") == 3


def test_a_failed_audit_leaves_main_unchanged(catalog):
    good = wap.stage(catalog, "cbb.games", "2026-12-09", "run-a", rows(3))
    wap.audit(catalog, good)
    wap.publish(catalog, good)
    before = wap._head(catalog.load_table("cbb.games"))
    bad = wap.stage(catalog, "cbb.games", "2026-12-10", "run-b", rows(5))
    with pytest.raises(wap.AuditFailed, match="expected 99"):
        wap.audit(catalog, bad, expected_rows=99)                   # a seeded bad batch
    assert wap._head(catalog.load_table("cbb.games")) == before     # main snapshot id unchanged
    assert scan_ds(catalog, "2026-12-10") == 0


def test_publish_refuses_when_main_moved_after_staging(catalog):
    a = wap.stage(catalog, "cbb.games", "2026-12-10", "run-a", rows(2))
    b = wap.stage(catalog, "cbb.games", "2026-12-11", "run-b", rows(2))
    wap.audit(catalog, a)
    wap.publish(catalog, a)
    with pytest.raises(RuntimeError, match="changed since staging"):
        wap.publish(catalog, b)


def test_publish_twice_is_harmless(catalog):
    s = wap.stage(catalog, "cbb.games", "2026-12-10", "run-1", rows(2))
    wap.audit(catalog, s)
    wap.publish(catalog, s)
    assert wap.publish(catalog, s)["already"] is True


def test_staging_the_same_run_twice_reuses_the_branch(catalog):
    first = wap.stage(catalog, "cbb.games", "2026-12-10", "run-1", rows(2))
    again = wap.stage(catalog, "cbb.games", "2026-12-10", "run-1", rows(2))
    assert first["snapshot_id"] == again["snapshot_id"] and again["rows"] == 2


def test_abandon_removes_the_branch(catalog):
    s = wap.stage(catalog, "cbb.games", "2026-12-10", "run-1", rows(2))
    wap.abandon(catalog, s)
    assert wap._head(catalog.load_table("cbb.games"), s["branch"]) is None
