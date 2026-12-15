"""增量抓取最近若干天的资源池快照，按天写入数据库。

当某池某小时帧数不足 12（采集器断档）时，用 Pod 生命周期数据（envs overlap）
按机器聚合卡时补齐缺失槽位，实现断档自愈。
"""
import collections
import json
import sys
import time
from datetime import datetime, timedelta, timezone

import config
import store
from pod_history_cli import PodHistoryClient, pod_npu

BJ = timezone(timedelta(hours=8))
FMT = "%Y-%m-%dT%H:%M:%SZ"
HOURS = config.HOURS
NH = len(HOURS)
client = PodHistoryClient(config.API_BASE, timeout=480)


def _mach_hint(pool, ip):
    """从历史快照文件里找某台机器（脱敏对齐）的卡数与规格，供回填新增机器使用。"""
    key = store.mask_ip(ip)
    try:
        for f in sorted(store.POOL_DIR.glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            for m in (d.get("pools", {}).get(pool, {}).get("machines") or []):
                if m.get("ip") == key:
                    return int(m.get("cards") or 0), m.get("st") or ""
    except Exception:
        pass
    return 0, ""


def backfill_pool(day, pool, frames, cards, st_map, hourly):
    """用 Pod overlap 聚合补齐缺帧槽位；返回补齐的 NPU Pod 数（0 表示未触发/无数据）。

    只处理已完全过去的槽位（防止把未来小时误标为已完成），只替换缺帧槽的机器卡时。
    """
    s = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=BJ) + timedelta(hours=HOURS[0])
    bounds = [s + timedelta(hours=k) for k in range(NH + 1)]
    envs = []
    for attempt in range(3):
        try:
            envs = (client.envs({
                "cluster": pool,
                "start_time": bounds[0].astimezone(timezone.utc).strftime(FMT),
                "end_time": bounds[NH].astimezone(timezone.utc).strftime(FMT),
                "match_mode": "overlap",
            }).get("envs") or [])
            break
        except Exception as err:
            print("    %s Pod聚合失败(%d) %s" % (pool, attempt + 1, str(err).splitlines()[0][:60]), flush=True)
            time.sleep(5)
    if not envs:
        return 0
    now = datetime.now(timezone.utc)
    agg = collections.defaultdict(lambda: [0.0] * NH)
    max_npu = {}
    n_npu = 0
    for ev in envs:
        npu = pod_npu(ev)
        if npu <= 0:
            continue
        n_npu += 1
        ip = ev.get("node_ip")
        if not ip:
            continue
        max_npu[ip] = max(max_npu.get(ip, 0), npu)
        try:
            st = datetime.fromisoformat(ev["created_at"].replace("Z", "+00:00"))
            en = (datetime.fromisoformat(ev["expires_at"].replace("Z", "+00:00"))
                  if ev.get("expires_at") else now)
        except Exception:
            continue
        if en > now:
            en = now
        for k in range(NH):
            if frames[k] >= 12 or bounds[k + 1].astimezone(timezone.utc) > now:
                continue
            ovs = max(st, bounds[k].astimezone(timezone.utc))
            ove = min(en, bounds[k + 1].astimezone(timezone.utc))
            if ove > ovs:
                agg[ip][k] += npu * (ove - ovs).total_seconds() / 3600.0
    if n_npu == 0:
        return 0
    # 新增机器：卡数/规格优先取历史快照，兜底取该机器最大单 Pod 请求卡数
    n_new = 0
    for ip in list(agg):
        if ip not in cards:
            c, st = _mach_hint(pool, ip)
            cards[ip] = c if c > 0 else max_npu.get(ip, 1)
            if st:
                st_map[ip] = st
            n_new += 1
    # 缺帧槽位统一替换为聚合值（部分帧的快照值偏低，不可靠）
    for ip in list(cards):
        for k in range(NH):
            if frames[k] < 12 and bounds[k + 1].astimezone(timezone.utc) <= now:
                hourly[ip][k] = 0.0
    for ip, arr in agg.items():
        for k in range(NH):
            if frames[k] < 12 and arr[k]:
                hourly[ip][k] = arr[k]
    done = 0
    for k in range(NH):
        if frames[k] < 12 and bounds[k + 1].astimezone(timezone.utc) <= now:
            frames[k] = 12
            done += 1
    if done:
        print("    %s Pod聚合回填 %d 个缺帧槽，新增机器 %d 台，NPU Pod %d 条"
              % (pool, done, n_new, n_npu), flush=True)
    return n_npu


def fetch_day(day):
    s = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=BJ)
    e = s + timedelta(days=1)
    pools = {}
    ok = 0
    for pool in config.POOLS:
        snaps = []
        reached = False
        for attempt in range(4):
            try:
                snaps = client.capacity({
                    "cluster": pool,
                    "start_time": s.astimezone(timezone.utc).strftime(FMT),
                    "end_time": e.astimezone(timezone.utc).strftime(FMT),
                })["snapshots"]
                reached = True
                break
            except Exception as err:
                print("  %s 失败(%d) %s" % (pool, attempt + 1, str(err).splitlines()[0][:60]), flush=True)
                time.sleep(5)
        if not reached:
            continue
        ok += 1
        cards = {}
        st_map = {}
        hourly = collections.defaultdict(lambda: [0.0] * NH)
        frames = [0] * NH
        for snap in snaps:
            if snap.get("status") != "ok":
                continue
            t = datetime.fromisoformat(snap["snapshot_time"].replace("Z", "+00:00")).astimezone(BJ)
            if not (HOURS[0] <= t.hour < HOURS[-1] + 1):
                continue
            k = t.hour - HOURS[0]
            frames[k] += 1
            for n in snap.get("nodes") or []:
                if n.get("node_ip") and n.get("service_type"):
                    st_map[n["node_ip"]] = n["service_type"]
            for ip, c in (snap.get("node_cards") or {}).items():
                cards[ip] = max(cards.get(ip, 0), int(c))
            for ip, u in (snap.get("node_used") or {}).items():
                hourly[ip][k] += u / 12.0
        if any(f < 12 for f in frames):
            backfill_pool(day, pool, frames, cards, st_map, hourly)
        pools[pool] = {
            "frames": frames,
            "machines": [
                {"ip": ip, "cards": cards[ip], "st": st_map.get(ip, ""),
                 "h": [round(v, 2) for v in hourly[ip]]}
                for ip in sorted(cards, key=lambda x: tuple(int(v) for v in x.split(".")))
            ],
        }
        print("  %-16s 机器=%2d 卡=%3d" % (pool, len(cards), sum(cards.values())), flush=True)
    if ok < max(1, len(config.POOLS) * 6 // 10):
        print("%s 成功池过少(%d/%d)，跳过写入" % (day, ok, len(config.POOLS)), flush=True)
        return False
    if not any(sum(p["frames"]) for p in pools.values()):
        print("%s 无有效采样（未到 9:00 或当日无数据），跳过写入" % day, flush=True)
        return True
    store.save_pool_day(day, pools)
    print("%s 已写入（%d/%d 池）" % (day, ok, len(config.POOLS)), flush=True)
    return True


if __name__ == "__main__":
    days = store.refresh_days()
    print("增量窗口：%s ~ %s" % (days[0], days[-1]), flush=True)
    failed = 0
    for d in days:
        if not fetch_day(d):
            failed += 1
    if failed == len(days):
        sys.exit(1)
