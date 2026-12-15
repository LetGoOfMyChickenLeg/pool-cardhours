"""集中配置。迁移时只需保证目录结构不变；路径均可用环境变量覆盖。"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = Path(os.environ.get("PH_OUT", str(BASE_DIR.parent)))
DB_DIR = Path(os.environ.get("PH_DB", str(BASE_DIR.parent / "pool_datebase")))
API_BASE = os.environ.get("PH_API", "https://pod-history-api.test.osinfra.cn")
HOST = os.environ.get("PH_HOST", "0.0.0.0")
PORT = int(os.environ.get("PH_PORT", "9527"))
AUTH_USER = os.environ.get("PH_AUTH_USER", "")
AUTH_PASS = os.environ.get("PH_AUTH_PASS", "")
PAGE_PASSWORD = os.environ.get("PH_PAGE_PASSWORD", "")

HOURS = list(range(9, 22))
POOLS = ["gy-001", "gy003", "gy-004", "gy-005", "gy006", "wlcb-001", "hk-001",
         "sz-lab", "sh-001", "sh-002", "cn12-001", "verl-hb3", "aiframework-hb3"]

REFRESH_DAYS = int(os.environ.get("PH_REFRESH_DAYS", "3"))
MAX_BACKFILL_DAYS = int(os.environ.get("PH_MAX_BACKFILL_DAYS", "31"))
PREP_HOURS = 72
PAGE_DAYS = int(os.environ.get("PH_PAGE_DAYS", "31"))
MAX_JOBS = int(os.environ.get("PH_MAX_JOBS", "5000"))

HTML_POOL = "pool_cardhours_hourly.html"
HTML_JOB = "pool_jobs_by_pool_day.html"
HTML_MAIN = "pool_cardhours.html"
JOB_ENC_FILE = "pool_jobs_enc.json"
