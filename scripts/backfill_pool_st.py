"""给已有资源池日文件补 service_type（节点规格），用于按 A2/A3/A5/310P 区分机器。

规格随时间基本不变，因此只抽首/中/末三天的午间快照建立一个 IP -> 规格 的映射，
再回填到所有日文件；映射里没有的机器用同池最常见的规格兜底。
可重复执行，已有 st 的机器不覆盖。
"""
import collections
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import config
import store
from pod_history_cli import PodHistoryClient

BJ = timezone(timedelta(hours=8))
FMT = "%Y-%m-%dT%H:%M:%SZ"
client = PodHistoryClient(config.API_BASE, timeout=300, retries=1)

days = store.pool_days()
if not days:
    raise SystemExit("没有资源池日文件")


def sample_st(pool, day):
    s = datetime.strptime(day, "%Y-%m-%d").replace(hour=12, tzinfo=BJ)
    q = {"cluster": pool, "start_time": s.astimezone(timezone.utc).strftime(FMT),
         "end_time": (s + timedelta(hours=1)).astimezone(timezone.utc).strftime(FMT)}
    out = {}
    for snap in client.capacity(q).get("snapshots") or []:
        if snap.get("status") != "ok":
            continue
        for n in snap.get("nodes") or []:
            if n.get("node_ip") and n.get("service_type"):
                out[store.mask_ip(n["node_ip"])] = n["service_type"]
    return out


samples = [days[0], days[len(days) // 2], days[-1]]
jobs = [(p, d) for p in config.POOLS for d in samples]
ip_st = collections.defaultdict(dict)
with ThreadPoolExecutor(max_workers=4) as ex:
    for (p, d), got in zip(jobs, ex.map(lambda a: sample_st(*a), jobs)):
        ip_st[p].update(got)
        print("采样 %-16s %s -> %d 台" % (p, d, len(got)), flush=True)

total = filled = 0
for day in days:
    path = store.POOL_DIR / (day + ".json")
    obj = json.loads(path.read_text(encoding="utf-8"))
    for pname, p in obj.get("pools", {}).items():
        known = ip_st.get(pname) or {}
        dominant = collections.Counter(known.values()).most_common(1)
        dom = dominant[0][0] if dominant else ""
        for m in p.get("machines", []):
            total += 1
            if not m.get("st"):
                m["st"] = known.get(m["ip"]) or dom
                if m["st"]:
                    filled += 1
    store._atomic_write(path, obj)

print("回填完成：机器 %d 台，补规格 %d 台" % (total, filled), flush=True)

comp = collections.defaultdict(collections.Counter)
last = json.loads((store.POOL_DIR / (days[-1] + ".json")).read_text(encoding="utf-8"))
for pname, p in last.get("pools", {}).items():
    for m in p.get("machines", []):
        comp[pname][m.get("st") or "-"] += 1
for pname in sorted(comp):
    print("  %-16s %s" % (pname, ", ".join("%s×%d" % kv for kv in sorted(comp[pname].items()))))
