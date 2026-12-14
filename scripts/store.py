"""按天分文件的本地数据库。

目录：<DB_DIR>/pool_days/<YYYY-MM-DD>.json 与 <DB_DIR>/job_days/<YYYY-MM-DD>.json
每次刷新只覆盖最近几天，历史文件不动，因此可长期累积。
"""
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config

POOL_DIR = config.DB_DIR / "pool_days"
JOB_DIR = config.DB_DIR / "job_days"
NH = len(config.HOURS)
BJ = timezone(timedelta(hours=8))


def ensure():
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    JOB_DIR.mkdir(parents=True, exist_ok=True)


def _scan(folder):
    if not folder.exists():
        return []
    return sorted(p.stem for p in folder.glob("*.json") if len(p.stem) == 10)


def pool_days():
    return _scan(POOL_DIR)


def job_days():
    return _scan(JOB_DIR)


def common_days():
    return sorted(set(pool_days()) & set(job_days()))


def refresh_days():
    """从库内最后一天补到今天（含）；库为空时退回最近 REFRESH_DAYS 天。"""
    days = common_days()
    today = datetime.now(BJ).date()
    if days:
        last = datetime.strptime(days[-1], "%Y-%m-%d").date()
        if last > today:
            last = today
    else:
        last = today - timedelta(days=config.REFRESH_DAYS - 1)
    n = (today - last).days + 1
    n = max(1, min(n, config.MAX_BACKFILL_DAYS))
    return [(today - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def _atomic_write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def mask_ip(ip):
    """主机号转两位十六进制并在末位前插入确定性伪随机位，幂等，如 192.0.2.255 → 192.0.2.f8f。"""
    parts = str(ip).split(".")
    if len(parts) == 4 and parts[3].isdigit():
        h = format(int(parts[3]), "x")
        if len(h) == 1:
            h = "0" + h
        d = format(random.Random(str(ip)).randrange(16), "x")
        parts[3] = h[:-1] + d + h[-1]
    return ".".join(parts)


HW_NAMES = ["A2", "A3", "A5", "310P", "未标注"]
# 没有 service_type 时的兜底（老数据/新机器）
POOL_HW = {"gy-001": 0, "gy003": 3, "gy-004": 1, "gy-005": 1, "gy006": 0,
           "wlcb-001": 0, "hk-001": 0, "sz-lab": 4, "sh-001": 2, "sh-002": 2,
           "cn12-001": 1, "verl-hb3": 1, "aiframework-hb3": 1}


def hw_of(st, pool):
    """节点规格 -> 硬件代号：0=A2 1=A3 2=A5 3=310P 4=未标注"""
    s = str(st or "").upper()
    if "910A3" in s:
        return 1
    if "910B" in s:
        return 0
    if "310P" in s:
        return 3
    if s.startswith("NPU"):
        return 2
    return POOL_HW.get(pool, 4)


def save_pool_day(day, pools):
    ensure()
    safe = {}
    for pname, p in pools.items():
        safe[pname] = dict(p, machines=[dict(m, ip=mask_ip(m["ip"]))
                                        for m in p.get("machines", [])])
    _atomic_write(POOL_DIR / (day + ".json"),
                  {"day": day, "hours": config.HOURS, "pools": safe})


def save_job_day(day, jobs, pod_total, queue=None, rejected=None, qsec=None, machines=None):
    """写入单日 Job 数据；queue/rejected/qsec 为 池 -> 稀疏小时计数，machines 为 [池, 主机, 排队, 被拒] 列表。"""
    ensure()
    obj = {"day": day, "hours": config.HOURS, "jobs": jobs,
           "pod_total": round(pod_total, 1)}
    if queue:
        obj["queue"] = queue
    if rejected:
        obj["rejected"] = rejected
    if qsec:
        obj["qsec"] = qsec
    if machines:
        obj["machines"] = machines
    _atomic_write(JOB_DIR / (day + ".json"), obj)


def meta():
    return {
        "path": str(config.DB_DIR),
        "days": common_days(),
        "hours": config.HOURS,
        "pools": config.POOLS,
        "pool_days": len(pool_days()),
        "job_days": len(job_days()),
    }


def _sparse(arr):
    out = []
    for i, v in enumerate(arr):
        if v:
            out.append(i)
            out.append(v)
    return out


def load_merged(limit_days=None):
    days = common_days()
    if not days:
        raise SystemExit("数据库为空：%s" % config.DB_DIR)
    if limit_days:
        days = days[-limit_days:]
    nb = NH * len(days)

    merged_pools = {}
    for di, day in enumerate(days):
        obj = json.loads((POOL_DIR / (day + ".json")).read_text(encoding="utf-8"))
        day_pools = obj.get("pools", {})
        for pname in set(list(merged_pools) + list(day_pools)):
            dst = merged_pools.setdefault(pname, {"frames": [], "machines": {}})
            src = day_pools.get(pname)
            if src is None:
                dst["frames"] += [0] * NH
                for mm in dst["machines"].values():
                    mm["h"] += [0.0] * NH
                continue
            frames = (src.get("frames") or [])[:NH]
            dst["frames"] += frames + [0] * (NH - len(frames))
            present = {}
            for m in src.get("machines", []):
                present[m["ip"]] = m
                mm = dst["machines"].get(m["ip"])
                if mm is None:
                    # 中途才出现的机器，前面各天补零，保持与整体窗口对齐
                    mm = dst["machines"][m["ip"]] = {"ip": m["ip"], "cards": 0, "h": [0.0] * (di * NH), "st": ""}
                mm["cards"] = max(mm["cards"], int(m.get("cards", 0)))
                if m.get("st"):
                    mm["st"] = m["st"]
                h = (m.get("h") or [])[:NH]
                mm["h"] += h + [0.0] * (NH - len(h))
            for ip, mm in dst["machines"].items():
                if ip not in present:
                    mm["h"] += [0.0] * NH

    for p in merged_pools.values():
        for mm in p["machines"].values():
            if len(mm["h"]) < nb:
                mm["h"] += [0.0] * (nb - len(mm["h"]))

    pools_out = {}
    for pname, p in merged_pools.items():
        pools_out[pname] = {
            "frames": p["frames"],
            "machines": sorted(
                [{"ip": ip, "cards": mm["cards"], "h": [round(v, 2) for v in mm["h"]],
                  "st": mm.get("st", ""), "w": hw_of(mm.get("st"), pname)}
                 for ip, mm in p["machines"].items()],
                key=lambda x: tuple(x["ip"].split(".")),
            ),
        }

    job_map = {}
    pod_total = 0.0
    q_map, r_map, s_map = {}, {}, {}
    m_map = {}
    for di, day in enumerate(days):
        obj = json.loads((JOB_DIR / (day + ".json")).read_text(encoding="utf-8"))
        pod_total += float(obj.get("pod_total") or 0)
        off = di * NH
        for pname, sp in (obj.get("queue") or {}).items():
            dst = q_map.setdefault(pname, [0] * nb)
            for t in range(0, len(sp) - 1, 2):
                dst[off + sp[t]] += sp[t + 1]
        for pname, sp in (obj.get("rejected") or {}).items():
            dst = r_map.setdefault(pname, [0] * nb)
            for t in range(0, len(sp) - 1, 2):
                dst[off + sp[t]] += sp[t + 1]
        for pname, sp in (obj.get("qsec") or {}).items():
            dst = s_map.setdefault(pname, [0] * nb)
            for t in range(0, len(sp) - 1, 2):
                dst[off + sp[t]] += sp[t + 1]
        for row in obj.get("machines") or []:
            if len(row) < 4:
                continue
            key = (di, row[0], row[1])
            mm = m_map.get(key)
            if mm is None:
                mm = m_map[key] = [0, 0]
            mm[0] += int(row[2] or 0)
            mm[1] += int(row[3] or 0)
        for j in obj.get("jobs", []):
            rec = job_map.setdefault(j["j"], {"j": j["j"], "repo": j.get("repo", "unknown"),
                                               "p": {}, "pods": 0, "pd": [0] * nb})
            rec["pods"] += int(j.get("pods") or 0)
            if "pd" not in j:
                # 旧格式日文件没有小时桶，记下来事后按卡时比例回填
                rec["lp"] = rec.get("lp", 0) + int(j.get("pods") or 0)
            for pname, arr in (j.get("p") or {}).items():
                dst = rec["p"].setdefault(pname, [0] * nb)
                for k in range(min(NH, len(arr))):
                    dst[off + k] += arr[k]
            pd = j.get("pd") or []
            for t in range(0, len(pd) - 1, 2):
                rec["pd"][off + pd[t]] += pd[t + 1]

    for rec in job_map.values():
        lp = rec.get("lp") or 0
        if lp <= 0:
            continue
        w = [0.0] * nb
        for arr in rec["p"].values():
            for k in range(nb):
                w[k] += arr[k]
        tw = sum(w)
        if tw <= 0:
            rec["pd"][nb // 2] += lp
            continue
        shares = [lp * w[k] / tw for k in range(nb)]
        add = [int(x) for x in shares]
        rem = lp - sum(add)
        if rem > 0:
            order = sorted(range(nb), key=lambda i: shares[i] - add[i], reverse=True)
            for k in order[:rem]:
                add[k] += 1
        for k in range(nb):
            rec["pd"][k] += add[k]

    rows = []
    for rec in job_map.values():
        kept = {}
        for pname, arr in rec["p"].items():
            if sum(arr) / 10.0 < 0.5:
                continue
            kept[pname] = arr
        total = sum(sum(a) for a in kept.values()) / 10.0
        if total < 1.0:
            continue
        rows.append({
            "j": rec["j"], "repo": rec["repo"],
            "p": {pn: _sparse(a) for pn, a in kept.items()},
            "total": round(total, 1), "pods": rec["pods"], "pd": _sparse(rec["pd"]),
            "pt": sorted([[k, round(sum(v) / 10.0, 1)] for k, v in kept.items()], key=lambda x: -x[1]),
        })
    rows.sort(key=lambda x: -x["total"])

    pool_data = {"days": days, "hours": config.HOURS, "pools": pools_out}
    job_data = {"days": days, "hours": config.HOURS, "jobs": rows, "pod_total": round(pod_total, 1),
                "queue": {pn: _sparse(a) for pn, a in q_map.items()},
                "rejected": {pn: _sparse(a) for pn, a in r_map.items()},
                "qsec": {pn: _sparse(a) for pn, a in s_map.items()},
                "mach": sorted([[k[0], k[1], k[2], v[0], v[1]] for k, v in m_map.items()],
                               key=lambda x: -(x[3] + x[4]))[:600]}
    return pool_data, job_data
