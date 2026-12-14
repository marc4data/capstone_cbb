"""R-023: every network read is bounded and the limits come from config.yaml."""
import pytest

from cbb import runtime, snowflake_conn
from cbb.config import load_config

T = {"s3_connect_s": 3, "s3_request_s": 7, "glue_connect_s": 4, "glue_read_s": 9,
     "snowflake_login_s": 11, "snowflake_network_s": 22, "snowflake_statement_s": 33}
ENV = {"GLUE_WAREHOUSE": "s3://bucket/wh", "AWS_ACCESS_KEY_ID": "x", "AWS_SECRET_ACCESS_KEY": "y", "AWS_DEFAULT_REGION": "us-west-2"}


def test_every_timeout_is_in_config_and_positive():
    cfg = load_config()["timeouts"]
    assert set(cfg) == set(T)
    assert all(isinstance(v, (int, float)) and v > 0 for v in cfg.values())
    assert cfg["snowflake_statement_s"] < 172800          # the account default is two days


def test_snowflake_connection_sets_login_network_and_statement_timeouts(monkeypatch):
    seen = {}

    class Conn:
        def close(self): pass
    monkeypatch.setattr("snowflake.connector.connect", lambda **kw: seen.update(kw) or Conn())
    monkeypatch.setattr(snowflake_conn, "_der_private_key", lambda env: b"k")
    env = {"SNOWFLAKE_ACCOUNT": "a", "SNOWFLAKE_USER": "u", "SNOWFLAKE_ROLE": "r", "SNOWFLAKE_WAREHOUSE_LOAD": "w"}
    with snowflake_conn.connect(env, timeouts=T):
        pass
    assert seen["login_timeout"] == 11 and seen["network_timeout"] == 22
    assert seen["session_parameters"] == {"STATEMENT_TIMEOUT_IN_SECONDS": 33}


def test_catalog_s3_reads_and_writes_are_bounded():
    props = runtime.catalog_properties(T, env=ENV)
    assert props["s3.connect-timeout"] == "3" and props["s3.request-timeout"] == "7"


def test_catalog_glue_calls_are_bounded():
    cat = runtime.make_catalog(env=ENV, cfg={"timeouts": T})
    cfg = cat.glue.meta.config
    assert (cfg.connect_timeout, cfg.read_timeout) == (4, 9)
    assert cat.properties["s3.request-timeout"] == "7"


def test_a_timeout_is_an_ordinary_retryable_failure():
    """Airflow retries any task exception (default_args retries=2); the audit reads retry OSError (what pyarrow raises)."""
    from cbb.iceberg import wap
    calls = []

    class Scan:
        def to_arrow(self):
            calls.append(1)
            if len(calls) == 1:
                raise OSError("AWS Error NETWORK_CONNECTION during GetObject operation: Connection timed out")
            return "ok"
    assert wap.read_with_retry(Scan(), sleep=lambda n: None) == "ok" and len(calls) == 2
