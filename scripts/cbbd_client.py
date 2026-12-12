"""Build a CbbdClient from the environment, logging to logs/api_calls.jsonl (until ops.api_call_log exists)."""
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "include"))

from cbb.api import BudgetGuard, CbbdClient, FileCallLog  # noqa: E402
from cbb.config import load_config, require_env  # noqa: E402

def load_dotenv(path=ROOT / ".env"):
    """Load KEY=value lines into os.environ without overriding what is already set."""
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def make_client():
    cfg = load_config()
    log = FileCallLog(ROOT / "logs" / "api_calls.jsonl")
    guard = BudgetGuard(lambda callers: log.month_to_date(callers), cfg["budget"], alert=logging.getLogger("budget").warning)
    return CbbdClient(require_env("CBBD_API_KEY"), require_env("CBBD_BASE_URL"), log, guard, cfg["api"]), log
