"""增量抓取最近若干天的按池 Job 卡时，按天写入数据库。"""
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import config
import store
from pod_history_cli import PodHistoryClient, pod_npu

BJ = timezone(timedelta(hours=8))
FMT = "%Y-%m-%dT%H:%M:%SZ"
HOURS = config.HOURS
NH = len(HOURS)
POOLS = config.POOLS

client = PodHistoryClient(config.API_BASE, timeout=300, retries=1)
NOW = datetime.now(BJ)


DAYS = store.refresh_days()
WIN = [(datetime.strptime(d, "%Y-%m-%d").replace(hour=HOURS[0], tzinfo=BJ),
        datetime.strptime(d, "%Y-%m-%d").replace(hour=HOURS[-1] + 1, tzinfo=BJ)) for d in DAYS]
NB = len(DAYS) * NH

lock = threading.Lock()
seen = set()
jobs = {}
pod_total = {d: 0.0 for d in DAYS}
done = 0
fail = 0
t0 = time.time()


def dt(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def handle(cluster, envs):
    for e in envs:
        eid = e.get("env_id")
        if eid in seen:
            continue
        seen.add(eid)
        start = dt(e.get("created_at") or e.get("expires_at"))
        end = dt(e.get("expires_at") or NOW)
        if end > NOW:
            end = NOW
        if end <= start:
            continue
        npu = pod_npu(e)
        if npu <= 0:
            continue
        c = e.get("extend_env_comments") or {}
        name = str(c.get("job_display_name") or c.get("job_name") or e.get("name") or "unknown").strip()[:180]
        repo = str(c.get("job_repository") or c.get("repository") or c.get("organization") or "unknown").strip()[:80]
        arr = [0.0] * NB
        first = -1
        for di, (ws, we) in enumerate(WIN):
            lo, hi = max(start, ws), min(end, we)
            if hi <= lo:
                continue
            if first < 0:
                first = di
            for j in range(NH):
                hs = ws + timedelta(hours=j)
                ov = (min(hi, hs + timedelta(hours=1)) - max(lo, hs)).total_seconds() / 3600.0
                if ov > 0:
                    arr[di * NH + j] += npu * ov
            pod_total[DAYS[di]] += npu * (hi - lo).total_seconds() / 3600.0
        if first < 0:
            continue
        pod_di = pod_h = -1
        for di, (ws, we) in enumerate(WIN):
            if ws <= start < we:
                hh = start.hour - HOURS[0]
                if 0 <= hh < NH:
                    pod_di, pod_h = di, hh
                break
        rec = jobs.get(name)
        if rec is None:
            rec = jobs[name] = {"j": name, "repo": repo, "p": {}, "pods": 0, "first": first,
                                "pa": [0] * NB}
        rec["pods"] += 1
        if pod_di >= 0:
            rec["pa"][pod_di * NH + pod_h] += 1
        pa = rec["p"].get(cluster)
        if pa is None:
            pa = rec["p"][cluster] = [0.0] * NB
        for k in range(NB):
            pa[k] += arr[k]


def fetch_range(cluster, s, e):
    q = {"cluster": cluster, "start_time": s.astimezone(timezone.utc).strftime(FMT),
         "end_time": e.astimezone(timezone.utc).strftime(FMT)}
    last = None
    for attempt in range(5):
        try:
            return client.envs(q).get("envs") or []
        except Exception as err:
            last = err
            time.sleep(2 + 2 * attempt)
    raise RuntimeError("%s %s 失败: %s" % (cluster, s.strftime("%m-%d %H"), str(last).splitlines()[0][:50]))


def task_shard(cluster, di, h):
    s = WIN[di][0] + timedelta(hours=h - HOURS[0])
    return fetch_range(cluster, s, s + timedelta(hours=1))


def task_pre(cluster, k):
    s0 = WIN[0][0]
    return fetch_range(cluster, s0 - timedelta(hours=12 * (k + 1)), s0 - timedelta(hours=12 * k))


print("增量窗口：%s ~ %s" % (DAYS[0], DAYS[-1]), flush=True)
tasks = [("shard", p, di, h) for p in POOLS for di in range(len(DAYS)) for h in HOURS]
tasks += [("pre", p, k, 0) for p in POOLS for k in range(config.PREP_HOURS // 12)]

with ThreadPoolExecutor(max_workers=8) as ex:
    futs = {}
    for t in tasks:
        if t[0] == "shard":
            futs[ex.submit(task_shard, t[1], t[2], t[3])] = t
        else:
            futs[ex.submit(task_pre, t[1], t[2])] = t
    for f in as_completed(futs):
        t = futs[f]
        try:
            envs = f.result()
            with lock:
                handle(t[1], envs)
                done += 1
                if done % 100 == 0:
                    print("进度 %d/%d %.0fs pod=%d job=%d" % (done, len(tasks), time.time() - t0, len(seen), len(jobs)), flush=True)
        except Exception as err:
            fail += 1
            print("FAIL %s %s" % (t, str(err)[:70]), flush=True)
        if fail > 80:
            print("失败过多，终止", flush=True)
            break

if done == 0 or fail > max(20, len(tasks) // 5):
    print("成功切片过少(%d/%d, fail=%d)，保留旧 Job 数据" % (done, len(tasks), fail), flush=True)
    sys.exit(1)

for di, day in enumerate(DAYS):
    lo = di * NH
    day_jobs = []
    for rec in jobs.values():
        p = {}
        for pname, arr in rec["p"].items():
            seg = arr[lo:lo + NH]
            if sum(seg) / 10.0 < 0.1:
                continue
            p[pname] = [int(round(x * 10)) for x in seg]
        if p:
            day_jobs.append({"j": rec["j"], "repo": rec["repo"], "p": p,
                             "pods": rec["pods"] if rec["first"] == di else 0,
                             "pd": store._sparse(rec["pa"][lo:lo + NH])})
    if not day_jobs:
        print("%s 无 Job 数据（未到 9:00 或当日无数据），跳过写入" % day, flush=True)
        continue
    store.save_job_day(day, day_jobs, pod_total[day])
    print("%s job=%d pod卡时=%.1f" % (day, len(day_jobs), pod_total[day]), flush=True)

print("完成 done=%d fail=%d 用时=%.0fs" % (done, fail, time.time() - t0), flush=True)
