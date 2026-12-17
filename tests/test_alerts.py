from cbb import alerts


def test_no_url_skips_quietly():
    assert alerts.post("hi", url="") is False


def test_a_dead_url_returns_false_and_never_raises():
    assert alerts.post("hi", url="http://127.0.0.1:9/nothing", timeout_s=2) is False


def test_the_text_names_the_task_and_links_the_log():
    text = alerts.alert_text("cbb_daily", "dbt.dbt_test", "r1", "2026-12-17", 1, "http://log", ["boom"])
    assert "dbt.dbt_test" in text and "http://log" in text and "Data quality" in text


def test_dbt_failures_are_found_behind_the_outer_exception():
    from cbb.dbt_run import DbtTestsFailed
    try:
        try:
            raise DbtTestsFailed("x", [{"node": "zz", "status": "fail", "rows": 1, "message": "m"}])
        except DbtTestsFailed as inner:
            raise RuntimeError("outer") from inner
    except RuntimeError as outer:
        assert alerts.error_lines(outer) == ["outer", "• `zz` fail (1 rows): m"]


def test_without_dbt_nodes_only_the_first_line_is_kept():
    assert alerts.error_lines(RuntimeError("first\nsecond")) == ["first"]    