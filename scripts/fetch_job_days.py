"""增量抓取最近若干天的按池 Job 卡时与排队/被拒任务数，按天写入数据库。"""
import re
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
DUR_RE = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?$")


DAYS = store.refresh_days()
WIN = [(datetime.strptime(d, "%Y-%m-%d").replace(hour=HOURS[0], tzinfo=BJ),
        datetime.strptime(d, "%Y-%m-%d").replace(hour=HOURS[-1] + 1, tzinfo=BJ)) for d in DAYS]
NB = len(DAYS) * NH

lock = threading.Lock()
seen = set()
jobs = {}
pod_total = {d: 0.0 for d in DAYS}
qcnt = {p: [0] * NB for p in POOLS}     # 每小时新进入排队的任务数
qsec = {p: [0.0] * NB for p in POOLS}   # 每小时新进入排队任务的排队秒数合计
rcnt = {p: [0] * NB for p in POOLS}     # 每小时被拒任务数
mach = {d: {} for d in DAYS}            # 天 -> {(池, 机器): [排队数, 被拒数]}
done = 0
fail = 0
t0 = time.time()


def dt(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def parse_dur(s):
    """Go duration 字符串（如 1h13m17s / 54m6s）转秒，无法解析返回 0。"""
    m = DUR_RE.match(str(s or "").strip())
    if not m or not any(m.groups()):
        return 0.0
    h, mi, sec = m.groups()
    return int(h or 0) * 3600 + int(mi or 0) * 60 + float(sec or 0)


def slot_at(t):
    """时刻 -> 全局桶序号（天 × 小时）；不在 9:00-22:00 窗口内返回 -1。"""
    for di, (ws, we) in enumerate(WIN):
        if ws <= t < we:
            hh = t.hour - HOURS[0]
            return di * NH + hh if 0 <= hh < NH else -1
        if t < ws:
            break
    return -1


def bump_mach(di, pool, ip, qi, ri):
    """按 天 × 池 × 机器 累加排队/被拒次数。"""
    if di < 0 or not ip:
        return
    key = (pool, ip)
    cur = mach[DAYS[di]].get(key)
    if cur is None:
        cur = mach[DAYS[di]][key] = [0, 0]
    cur[0] += qi
    cur[1] += ri


def collect_queue(cluster, e):
    """排队 / 被拒采集：排队起点取 fed_queue_since，缺失时用 created_at - pending_duration 兜底。

    排队事件记在排队开始的时刻；被拒事件记在 rejected 发生时刻（expires_at）。
    """
    created_raw = e.get("created_at") or e.get("expires_at")
    if not created_raw:
        return
    created = dt(created_raw)
    delay = parse_dur(e.get("pending_duration"))
    qstart = None
    if e.get("fed_queue_since"):
        try:
            qstart = dt(e.get("fed_queue_since"))
        except Exception:
            qstart = None
    if qstart is None and delay > 0:
        qstart = created - timedelta(seconds=delay)
    if qstart is not None and qstart > created:
        qstart = None
    ip = str(e.get("node_ip") or "").strip()
    if qstart is not None:
        k = slot_at(qstart)
        if k >= 0:
            qcnt[cluster][k] += 1
            qsec[cluster][k] += (created - qstart).total_seconds()
            bump_mach(k // NH, cluster, ip, 1, 0)
    if str(e.get("status") or "") == "rejected":
        rt = dt(e["expires_at"]) if e.get("expires_at") else created
        k = slot_at(rt)
        if k >= 0:
            rcnt[cluster][k] += 1
            bump_mach(k // NH, cluster, ip, 0, 1)


def handle(cluster, envs):
    for e in envs:
        eid = e.get("env_id")
        if eid in seen:
            continue
        seen.add(eid)
        collect_queue(cluster, e)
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
    day_q = {p: store._sparse(qcnt[p][lo:lo + NH]) for p in POOLS if any(qcnt[p][lo:lo + NH])}
    day_r = {p: store._sparse(rcnt[p][lo:lo + NH]) for p in POOLS if any(rcnt[p][lo:lo + NH])}
    day_s = {p: store._sparse([int(round(x)) for x in qsec[p][lo:lo + NH]])
             for p in POOLS if any(qsec[p][lo:lo + NH])}
    day_m = sorted([[p, store.mask_ip(ip), v[0], v[1]] for (p, ip), v in mach[day].items() if v[0] or v[1]],
                   key=lambda x: -(x[2] + x[3]))[:120]
    if not (day_jobs or day_q or day_r):
        print("%s 无 Job 数据（未到 9:00 或当日无数据），跳过写入" % day, flush=True)
        continue
    store.save_job_day(day, day_jobs, pod_total[day],
                       queue=day_q, rejected=day_r, qsec=day_s, machines=day_m)
    print("%s job=%d pod卡时=%.1f 排队=%d 被拒=%d" % (
        day, len(day_jobs), pod_total[day], sum(sum(day_q[p][1::2]) for p in day_q),
        sum(sum(day_r[p][1::2]) for p in day_r)), flush=True)

print("完成 done=%d fail=%d 用时=%.0fs" % (done, fail, time.time() - t0), flush=True)
