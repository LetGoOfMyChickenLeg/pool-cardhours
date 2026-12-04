import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import store

BJ = timezone(timedelta(hours=8))
LOGS = config.BASE_DIR / "logs"

STEPS = [
    ("增量抓取资源池快照", "fetch_pool_days.py"),
    ("增量抓取 Job 卡时", "fetch_job_days.py"),
    ("合并历史并生成页面", "build_page.py"),
]


def main():
    days = store.common_days()
    rd = store.refresh_days()
    print("数据库：%s，已有 %d 天（%s ~ %s），本次补抓 %s ~ %s" % (
        config.DB_DIR, len(days), days[0] if days else "-", days[-1] if days else "-",
        rd[0], rd[-1]), flush=True)
    if "--dry-run" in sys.argv:
        for title, script in STEPS:
            print("将执行：%s -> %s" % (title, script))
        return 0

    LOGS.mkdir(exist_ok=True)
    log_path = LOGS / ("refresh_%s.log" % datetime.now(BJ).strftime("%Y%m%d_%H%M%S"))
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    t0 = time.time()
    with open(log_path, "w", encoding="utf-8") as log:
        for title, script in STEPS:
            log.write("\n=== %s (%s) ===\n" % (title, script))
            log.flush()
            print("开始：%s" % title, flush=True)
            proc = subprocess.run(
                [sys.executable, str(config.BASE_DIR / script)],
                cwd=str(config.BASE_DIR), env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            )
            log.write(proc.stdout or "")
            log.flush()
            print("完成：%s（退出码 %d）" % (title, proc.returncode), flush=True)
            if proc.returncode != 0:
                print("失败，页面保持上一版；日志：%s" % log_path, flush=True)
                return proc.returncode
        log.write("\n全部完成，用时 %.0f 秒\n" % (time.time() - t0))
    print("全部完成，用时 %.0f 秒，日志：%s" % (time.time() - t0, log_path), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
