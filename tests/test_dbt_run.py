"""dbt inside cbb_daily (R-007): command lines, tagging, summaries, failure rules, and the dbt project's agreement with config.yaml."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from cbb import dbt_run
from cbb.config import load_config

DBT = Path(__file__).resolve().parents[1] / "dbt"


def _fake_runner(tmp_path, results, returncode=0, step="build"):
    (tmp_path / "target").mkdir(exist_ok=True)
    name = "sources.json" if step == "freshness" else "run_results.json"
    (tmp_path / "target" / name).write_text(json.dumps({"results": results}))
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return SimpleNamespace(returncode=returncode, stdout="out", stderr="")
    return run, seen


def test_step_carries_the_run_tag_and_project_paths(tmp_path):
    run, seen = _fake_runner(tmp_path, [])
    dbt_run.run_step("build", dag="cbb_daily", task="dbt.dbt_build", ds="2026-12-14", run="r1", project_dir=tmp_path, runner=run, environ={"A": "1"})
    assert json.loads(seen["env"]["DBT_QUERY_TAG"]) == {"dag": "cbb_daily", "task": "dbt.dbt_build", "ds": "2026-12-14", "run": "r1"}
    assert seen["env"]["A"] == "1" and "--exclude-resource-type" in seen["cmd"] and str(tmp_path) in seen["cmd"]


def test_tests_run_last_and_never_with_unit_tests():
    assert dbt_run.STEPS["build"][-2:] == ["--exclude-resource-type", "test"]
    assert dbt_run.STEPS["test"][-2:] == ["--exclude-resource-type", "unit_test"]


def test_summary_counts_by_type_and_names_warned_tests(tmp_path):
    res = [{"unique_id": "model.cbb.fct_game", "status": "success"},
           {"unique_id": "test.cbb.dq_box_score_sum.abc", "status": "warn", "failures": 14},
           {"unique_id": "test.cbb.unique_x.def", "status": "pass", "failures": 0}]
    run, _ = _fake_runner(tmp_path, res, step="test")
    out = dbt_run.run_step("test", dag="d", task="t", ds="2026-12-14", run="r", project_dir=tmp_path, runner=run)
    assert out["counts"] == {"model": {"success": 1}, "test": {"warn": 1, "pass": 1}}
    assert out["warned"] == [{"test": "dq_box_score_sum", "rows": 14}] and out["failed"] == []


def test_an_erroring_test_fails_the_step(tmp_path):
    res = [{"unique_id": "test.cbb.dq_domain.abc", "status": "fail", "failures": 2, "message": "Got 2 results"}]
    run, _ = _fake_runner(tmp_path, res, returncode=1, step="test")
    with pytest.raises(dbt_run.DbtFailed, match="dq_domain"):
        dbt_run.run_step("test", dag="d", task="t", ds="2026-12-14", run="r", project_dir=tmp_path, runner=run)


def test_quarantine_share_over_the_limit_fails_and_under_passes():
    dbt_run.check_quarantine_share({"quarantined_games": 18, "games": 12391, "share_pct": 0.145, "by_rule": {}}, 2.0)
    with pytest.raises(dbt_run.DbtTestsFailed, match="quarantined"):
        dbt_run.check_quarantine_share({"quarantined_games": 500, "games": 12391, "share_pct": 4.04, "by_rule": {"box_score_sum": 500}}, 2.0)


def test_quarantine_summary_refuses_unsafe_identifiers():
    with pytest.raises(ValueError):
        dbt_run.quarantine_summary(lambda sql: [], "BOOTCAMP; drop", "M", "Q")


def test_dbt_project_agrees_with_config_yaml():
    project = yaml.safe_load((DBT / "dbt_project.yml").read_text())
    cfg = load_config()
    assert project["vars"]["game_tz"] == cfg["time"]["game_tz"]
    assert project["vars"]["lookback_days"] == cfg["daily"]["lookback_days"]
    assert project["vars"]["allow_full_refresh"] is False
    # R-030: every content rule has one home, config.yaml; dbt reads the same values
    assert project["vars"]["content"] == cfg["content"]
    assert project["vars"]["z_min_prior_games"] == cfg["content"]["standout"]["min_prior_games"]


def test_every_raw_dataset_is_a_dbt_source_and_daily_ones_have_freshness():
    from cbb.iceberg import datasets
    src = yaml.safe_load((DBT / "models" / "staging" / "cbbd" / "_cbbd__sources.yml").read_text())["sources"][0]
    tables = {t["name"]: t for t in src["tables"]}
    assert set(tables) == set(datasets.SPECS)
    cfg = load_config()["daily"]
    daily = {d["dataset"] for kind in ("windowed", "per_date", "season_wide") for d in cfg[kind]}
    assert len(daily) == 10
    for name, table in tables.items():
        f = table["config"]["freshness"]
        if name in daily:                                  # R-038: everything the daily run loads (DQ-07)
            assert f, f"{name} is loaded daily but has no freshness"
            assert f["warn_after"]["count"] == 30 and f["error_after"]["count"] == 54
        else:
            assert f is None, f"{name} is not loaded daily, so freshness would only ever fail"


def test_a_failed_test_is_deterministic(tmp_path):
    res = [{"unique_id": "test.cbb.dq_domain.abc", "status": "fail", "failures": 3, "message": "Got 3 results"}]
    run, _ = _fake_runner(tmp_path, res, returncode=1, step="test")
    with pytest.raises(dbt_run.DbtTestsFailed):
        dbt_run.run_step("test", dag="d", task="t", ds="2026-12-14", run="r", project_dir=tmp_path, runner=run)


def test_an_erroring_model_may_be_transient(tmp_path):
    res = [{"unique_id": "model.cbb.fct_game", "status": "error", "message": "Warehouse timeout"}]
    run, _ = _fake_runner(tmp_path, res, returncode=1, step="build")
    with pytest.raises(dbt_run.DbtFailed) as caught:
        dbt_run.run_step("build", dag="d", task="t", ds="2026-12-14", run="r", project_dir=tmp_path, runner=run)
    assert not isinstance(caught.value, dbt_run.DbtTestsFailed)


def test_a_quarantine_breach_lists_one_item_per_rule():
    with pytest.raises(dbt_run.DbtTestsFailed) as caught:
        dbt_run.check_quarantine_share({"quarantined_games": 18, "games": 12392, "share_pct": 0.145,
                                        "by_rule": {"box_score_sum": 14, "implausible_score": 1}}, 0.0)
    assert [f["node"] for f in caught.value.failed] == ["box_score_sum", "implausible_score"]
    assert "{" not in str(caught.value)