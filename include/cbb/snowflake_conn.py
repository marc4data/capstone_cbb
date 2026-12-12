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
def connect(environ=None, warehouse_var="SNOWFLAKE_WAREHOUSE_LOAD"):
    import snowflake.connector
    env = environ if environ is not None else os.environ
    conn = snowflake.connector.connect(
        account=require_env("SNOWFLAKE_ACCOUNT", env), user=require_env("SNOWFLAKE_USER", env),
        role=require_env("SNOWFLAKE_ROLE", env), warehouse=require_env(warehouse_var, env),
        private_key=_der_private_key(env), login_timeout=30, network_timeout=60)
    try:
        yield conn
    finally:
        conn.close()
