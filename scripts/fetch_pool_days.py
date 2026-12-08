"""增量抓取最近若干天的资源池快照，按天写入数据库。"""
import collections
import sys
import time
from datetime import datetime, timedelta, timezone

import config
import store
from pod_history_cli import PodHistoryClient

BJ = timezone(timedelta(hours=8))
FMT = "%Y-%m-%dT%H:%M:%SZ"
HOURS = config.HOURS
NH = len(HOURS)
client = PodHistoryClient(config.API_BASE, timeout=480)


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
