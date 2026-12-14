"""One way to open Snowflake: key-pair auth from the environment. DAG tasks wrap it in tagged_connection (OP-20)."""
from __future__ import annotations

import os
from contextlib import contextmanager

from cbb.config import require_env


def _der_private_key(environ):
    from cryptography.hazmat.primitives import serialization
    path = os.path.expanduser(require_env("SNOWFLAKE_PRIVATE_KEY_PATH", environ))
    passphrase = (environ.get("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE") or "").encode() or None
    with open(path, "rb") as fh:
        key = serialization.load_pem_private_key(fh.read(), passphrase)
    return key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


@contextmanager
def connect(environ=None, warehouse_var="SNOWFLAKE_WAREHOUSE_LOAD", timeouts=None):
    """Open Snowflake with every wait bounded (R-023): login, network and, server side, one statement."""
    import snowflake.connector
    from cbb.config import load_config
    env = environ if environ is not None else os.environ
    t = timeouts or load_config()["timeouts"]
    conn = snowflake.connector.connect(
        account=require_env("SNOWFLAKE_ACCOUNT", env), user=require_env("SNOWFLAKE_USER", env),
        role=require_env("SNOWFLAKE_ROLE", env), warehouse=require_env(warehouse_var, env),
        private_key=_der_private_key(env), login_timeout=t["snowflake_login_s"], network_timeout=t["snowflake_network_s"],
        session_parameters={"STATEMENT_TIMEOUT_IN_SECONDS": int(t["snowflake_statement_s"])})
    try:
        yield conn
    finally:
        conn.close()
