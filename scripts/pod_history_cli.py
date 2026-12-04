#!/usr/bin/env python3
"""pod-history-api 查询命令行工具。

封装 https://pod-history-api.test.osinfra.cn 的四个接口：
  health    健康检查
  pods      Pod 生命周期查询（GET /api/v1/envs/history）
  atomgit   AtomGit CI 查询，支持分页（GET /api/v1/envs/history/atomgit）
  capacity  集群卡数快照（GET /api/v1/clusters/capacity）
  stats     NPU 卡时 / 利用率统计

仅依赖标准库。服务使用自签证书，默认跳过 TLS 校验（等价 curl -k）。
"""

from __future__ import annotations

import argparse
import json
import re
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone, tzinfo

DEFAULT_BASE_URL = "https://pod-history-api.test.osinfra.cn"
DEFAULT_TZ = "Asia/Shanghai"
FIXED_OFFSETS = {"Asia/Shanghai": 8, "Asia/Hong_Kong": 8, "Asia/Singapore": 8, "UTC": 0}
SOURCES = ("github-action", "atomgit-action", "buildkite", "unknown")


class ApiError(RuntimeError):
    pass


# --------------------------------------------------------------------------- 时间处理


def load_tz(name: str) -> tzinfo:
    match = re.fullmatch(r"([+-])(\d{1,2}):?(\d{2})?", name)
    if match:
        sign = -1 if match.group(1) == "-" else 1
        hours, minutes = int(match.group(2)), int(match.group(3) or 0)
        return timezone(sign * timedelta(hours=hours, minutes=minutes))
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name)
    except Exception:
        if name not in FIXED_OFFSETS:
            raise SystemExit(f"无法识别的时区: {name}（可传 Asia/Shanghai 或 +08:00）")
        return timezone(timedelta(hours=FIXED_OFFSETS[name]))


def tz_label(tz: tzinfo) -> str:
    offset = datetime.now(tz).utcoffset() or timedelta()
    total = int(offset.total_seconds())
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    return f"{sign}{total // 3600:02d}:{total % 3600 // 60:02d}"


def parse_time(text: str, tz: tzinfo) -> datetime:
    """支持 now / -2h / -30m / 2026-11-18 / 2026-11-18 15:00 / 带 Z 或偏移的 ISO8601。"""
    raw = text.strip()
    now = datetime.now(tz)
    if raw.lower() in ("now", "现在"):
        return now.astimezone(timezone.utc)
    relative = re.fullmatch(r"-(\d+(?:\.\d+)?)([smhd])", raw)
    if relative:
        amount = float(relative.group(1))
        unit = {"s": 1, "m": 60, "h": 3600, "d": 86400}[relative.group(2)]
        return (now - timedelta(seconds=amount * unit)).astimezone(timezone.utc)
    candidate = raw.replace("Z", "+00:00").replace("z", "+00:00")
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        raise SystemExit(f"无法解析时间: {text}（示例: 2026-11-18T00:00:00Z / '2026-11-18 08:00' / -2h）")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(timezone.utc)


def to_api(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_local_text(dt: datetime, tz: tzinfo) -> str:
    return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")


def parse_response_time(text: str) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def human_seconds(seconds) -> str:
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return "-"
    if total < 60:
        return f"{total}s"
    if total < 3600:
        return f"{total // 60}m{total % 60:02d}s"
    return f"{total // 3600}h{total % 3600 // 60:02d}m"


# --------------------------------------------------------------------------- HTTP 客户端


class PodHistoryClient:
    def __init__(self, base_url: str, timeout: float = 180.0, verify: bool = False, retries: int = 2):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self.context = ssl.create_default_context() if verify else ssl._create_unverified_context()

    def get(self, path: str, params: dict | None = None) -> dict:
        query = {k: v for k, v in (params or {}).items() if v not in (None, "", [], ())}
        url = self.base_url + path
        encoded = urllib.parse.urlencode(query, doseq=True)
        if encoded:
            url = f"{url}?{encoded}"

        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            request = urllib.request.Request(
                url, headers={"Accept": "application/json", "User-Agent": "pod-history-cli/1.0"}
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout, context=self.context) as response:
                    body = response.read().decode("utf-8", "replace")
                break
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")[:500]
                raise ApiError(f"HTTP {error.code} {url}\n{detail}") from error
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                if attempt < self.retries:
                    time.sleep(1.5 * (attempt + 1))
        else:
            raise ApiError(f"请求失败: {url}\n{last_error}")

        try:
            data = json.loads(body)
        except json.JSONDecodeError as error:
            raise ApiError(f"响应不是合法 JSON: {url}\n{body[:200]!r}") from error
        if not isinstance(data, dict):
            raise ApiError(f"响应结构异常: {url}\n{str(data)[:200]}")
        return data

    # 接口四
    def health(self) -> dict:
        return self.get("/api/v1/health")

    # 接口一
    def envs(self, query: dict) -> dict:
        return self.get("/api/v1/envs/history", query)

    # 接口二
    def envs_atomgit(self, query: dict, limit: int, offset: int) -> dict:
        return self.get("/api/v1/envs/history/atomgit", {**query, "limit": limit, "offset": offset})

    # 接口三
    def capacity(self, params: dict | None = None) -> dict:
        return self.get("/api/v1/clusters/capacity", params)


# --------------------------------------------------------------------------- 数据提取


def pod_npu(pod: dict) -> int:
    devices = (pod.get("resource_summary") or {}).get("devices") or []
    for device in devices:
        try:
            return int(device.get("npu") or 0)
        except (TypeError, ValueError):
            continue
    return 0


def pod_card_seconds(pod: dict) -> float:
    try:
        return pod_npu(pod) * float(pod.get("ttl_seconds") or 0)
    except (TypeError, ValueError):
        return 0.0


def pod_comment(pod: dict, key: str) -> str:
    return ((pod.get("extend_env_comments") or {}).get(key) or "") or ""


def is_ci_pod(pod: dict) -> bool:
    """CI job pod：-workflow 后缀（GitHub Action），或带工作流信息的 -pod（AtomGit）。"""
    if str(pod.get("name") or "").endswith("-workflow"):
        return True
    comments = pod.get("extend_env_comments") or {}
    return bool(comments.get("workflow_ref") or comments.get("repository"))


def pod_workflow_ref(pod: dict) -> str:
    return pod_comment(pod, "workflow_ref")


# --------------------------------------------------------------------------- 输出


def clip(text: str, limit: int) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [display_width(h) for h in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], display_width(cell))
    line = "  ".join(h + " " * (widths[i] - display_width(h)) for i, h in enumerate(headers))
    print(line.rstrip())
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print("  ".join(cell + " " * (widths[i] - display_width(cell)) for i, cell in enumerate(row)).rstrip())


def dump_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def note(message: str) -> None:
    print(message, file=sys.stderr)


# --------------------------------------------------------------------------- 公共参数


def add_query_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--start", default="-1h", help="起始时间，UTC 或本地时间（默认 -1h），如 2026-11-18T00:00:00Z")
    parser.add_argument("--end", default="now", help="结束时间（默认 now）")
    parser.add_argument(
        "--match-mode",
        choices=("created", "released", "overlap"),
        default="created",
        help="created=按启动时间 / released=按终止时间 / overlap=时间段有交集（默认 created）",
    )
    parser.add_argument("--cluster", help="集群过滤，如 sh-001、sz-lab")
    parser.add_argument("--status", action="append", help="状态过滤，可重复传入，如 released / rejected / expired / active / provisioning")
    parser.add_argument("--name-prefix", dest="name_prefix", help="Pod 名前缀过滤")
    parser.add_argument("--source", choices=SOURCES, help="来源过滤")
    parser.add_argument("--json", action="store_true", help="输出原始 JSON")


def add_common_args(parser: argparse.ArgumentParser, suppress: bool = False) -> None:
    base_url_default = argparse.SUPPRESS if suppress else DEFAULT_BASE_URL
    timeout_default = argparse.SUPPRESS if suppress else 180.0
    tz_default = argparse.SUPPRESS if suppress else DEFAULT_TZ
    verify_default = argparse.SUPPRESS if suppress else False
    parser.add_argument("--base-url", default=base_url_default, help=f"服务地址（默认 {DEFAULT_BASE_URL}）")
    parser.add_argument("--timeout", type=float, default=timeout_default, help="单次请求超时秒数（默认 180）")
    parser.add_argument("--tz", default=tz_default, help=f"本地时区，用于解析/显示时间（默认 {DEFAULT_TZ}）")
    parser.add_argument("--verify", action="store_true", default=verify_default, help="校验 TLS 证书（默认跳过，因服务为自签证书）")


def resolve_window(args) -> tuple[datetime, datetime]:
    tz = load_tz(args.tz)
    end = parse_time(args.end, tz)
    start = parse_time(args.start, tz)
    if start >= end:
        raise SystemExit("起始时间必须早于结束时间")
    if end - start > timedelta(hours=24) and not args.json:
        note("提示: 时间窗口超过 24 小时，主路由数据量大可能较慢，建议加 --cluster / --name-prefix 缩小范围")
    return start, end


def build_env_query(args, start: datetime, end: datetime) -> dict:
    return {
        "start_time": to_api(start),
        "end_time": to_api(end),
        "match_mode": args.match_mode,
        "cluster": args.cluster,
        "status": args.status,
        "name_prefix": args.name_prefix,
        "source": args.source,
    }


def filter_pods(pods: list[dict], args) -> list[dict]:
    result = pods
    if getattr(args, "ci_only", False):
        result = [pod for pod in result if is_ci_pod(pod)]
    pr = getattr(args, "pr", None)
    if pr:
        result = [pod for pod in result if pr in pod_workflow_ref(pod)]
    return result


def sort_pods(pods: list[dict]) -> list[dict]:
    return sorted(pods, key=lambda pod: (pod.get("created_at") or ""))


def print_pods(pods: list[dict], args, tz: tzinfo) -> None:
    rows = []
    for pod in pods:
        created = parse_response_time(pod.get("created_at") or "")
        rows.append(
            [
                to_local_text(created, tz) if created else "-",
                pod.get("duration") or human_seconds(pod.get("ttl_seconds")),
                pod.get("cluster") or "-",
                pod.get("status") or "-",
                str(pod_npu(pod) or "-"),
                clip(pod.get("name") or "-", 46),
                clip(pod_comment(pod, "job_display_name") or pod_comment(pod, "repository") or "-", 52),
            ]
        )
    headers = [f"创建时间({tz_label(tz)})", "时长", "集群", "状态", "NPU", "Pod 名", "Job / 仓库"]
    print_table(headers, rows)


# --------------------------------------------------------------------------- 子命令


def cmd_health(client: PodHistoryClient, args) -> int:
    data = client.health()
    if args.json:
        dump_json(data)
    else:
        print(f"status={data.get('status')}  service={data.get('service')}  mode={data.get('mode')}")
    return 0


def cmd_pods(client: PodHistoryClient, args) -> int:
    tz = load_tz(args.tz)
    start, end = resolve_window(args)
    data = client.envs(build_env_query(args, start, end))
    pods = sort_pods(filter_pods(data.get("envs") or [], args))
    if args.json:
        dump_json({"count": len(pods), "envs": pods})
        return 0
    print_pods(pods, args, tz)
    note(f"共 {len(pods)} 条（{to_api(start)} ~ {to_api(end)} UTC）")
    return 0


def fetch_atomgit_pages(client: PodHistoryClient, args, start, end) -> list[dict]:
    query = build_env_query(args, start, end)
    limit = max(1, min(5000, args.limit))
    if args.limit != limit:
        note(f"提示: limit 超出 1~5000，已按 {limit} 处理")
    collected: list[dict] = []
    offset = args.offset
    for page in range(1, args.max_pages + 1):
        data = client.envs_atomgit(query, limit, offset)
        batch = data.get("envs") or []
        collected.extend(batch)
        note(f"第 {page} 页: offset={offset} 返回 {len(batch)} 条")
        if len(batch) < limit:
            return collected
        offset += limit
    note(f"已达最大页数 {args.max_pages}，可能仍有剩余数据，可加大 --max-pages 或提升 limit")
    return collected


def cmd_atomgit(client: PodHistoryClient, args) -> int:
    tz = load_tz(args.tz)
    start, end = resolve_window(args)
    if args.all:
        pods = fetch_atomgit_pages(client, args, start, end)
        pods = sort_pods(filter_pods(pods, args))
        if args.json:
            dump_json({"count": len(pods), "envs": pods})
        else:
            print_pods(pods, args, tz)
            note(f"共 {len(pods)} 条（自动翻页）")
        return 0

    limit = max(1, min(5000, args.limit))
    query = build_env_query(args, start, end)
    data = client.envs_atomgit(query, limit, args.offset)
    pods = sort_pods(filter_pods(data.get("envs") or [], args))
    if args.json:
        dump_json({"count": len(pods), "envs": pods})
        return 0
    print_pods(pods, args, tz)
    note(f"本页 {len(pods)} 条（limit={limit}, offset={args.offset}）；count < limit 即为最后一页")
    return 0


def cmd_capacity(client: PodHistoryClient, args) -> int:
    tz = load_tz(args.tz)
    params: dict = {"cluster": args.cluster}
    if bool(args.start) != bool(args.end):
        raise SystemExit("--start 与 --end 必须同时提供")
    if args.start and args.end:
        start = parse_time(args.start, tz)
        end = parse_time(args.end, tz)
        if start >= end:
            raise SystemExit("起始时间必须早于结束时间")
        params["start_time"] = to_api(start)
        params["end_time"] = to_api(end)

    data = client.capacity(params)
    snapshots = data.get("snapshots") or []
    if args.json:
        dump_json(data)
        return 0
    rows = []
    for item in snapshots:
        stamp = parse_response_time(item.get("snapshot_time") or "")
        rows.append(
            [
                item.get("cluster") or "-",
                to_local_text(stamp, tz) if stamp else "-",
                str(item.get("total_cards", "-")),
                str(item.get("used_cards", "-")),
                str(item.get("available_cards", "-")),
                str(item.get("node_count", "-")),
                item.get("status") or "-",
            ]
        )
    print_table([f"集群", f"快照时间({tz_label(tz)})", "总卡", "已用", "可用", "节点数", "状态"], rows)
    note(f"共 {len(snapshots)} 条快照")

    if args.details:
        for item in snapshots:
            stamp = parse_response_time(item.get("snapshot_time") or "")
            title = f"{item.get('cluster')} @ {to_local_text(stamp, tz) if stamp else '-'}"
            print(f"\n{title}")
            if item.get("error"):
                print(f"  采集错误: {item['error']}")
            node_rows = [
                [node.get("node_ip") or "-", node.get("service_type") or "-", str(node.get("cards", "-")), str(node.get("used", "-"))]
                for node in item.get("nodes") or []
            ]
            if node_rows:
                print_table(["节点 IP", "规格", "卡数", "已用"], node_rows)
    return 0


def group_value(pod: dict, by: str) -> str:
    if by == "repo":
        return pod_comment(pod, "repository") or "unknown"
    if by == "cluster":
        return pod.get("cluster") or "unknown"
    if by == "source":
        return pod.get("source") or "unknown"
    if by == "job":
        return pod_comment(pod, "job_display_name") or "unknown"
    raise SystemExit(f"不支持的 --by: {by}")


def cmd_stats(client: PodHistoryClient, args) -> int:
    start, end = resolve_window(args)
    data = client.envs(build_env_query(args, start, end))
    pods = data.get("envs") or []
    ci_pods = [pod for pod in pods if is_ci_pod(pod)]
    if args.pr:
        ci_pods = [pod for pod in ci_pods if args.pr in pod_workflow_ref(pod)]
    if not ci_pods:
        note(f"窗口内没有 CI job pod（-workflow 结尾）记录，共拉取 {len(pods)} 条 Pod")
        return 0

    buckets: dict[str, list[dict]] = {}
    for pod in ci_pods:
        buckets.setdefault(group_value(pod, args.by), []).append(pod)

    hours = (end - start).total_seconds() / 3600
    stats = []
    for key, items in buckets.items():
        card_hours = sum(pod_card_seconds(pod) for pod in items) / 3600
        stats.append(
            {
                "group": key,
                "pods": len(items),
                "cards": sum(pod_npu(pod) for pod in items),
                "card_hours": round(card_hours, 2),
            }
        )
    stats.sort(key=lambda item: -item["card_hours"])
    total_card_hours = sum(item["card_hours"] for item in stats)

    utilization = []
    if args.utilization:
        clusters = {pod.get("cluster") for pod in ci_pods if pod.get("cluster")}
        for cluster in sorted(clusters):
            snapshot = client.capacity(
                {"cluster": cluster, "start_time": to_api(start), "end_time": to_api(end)}
            )
            totals = [item.get("total_cards") or 0 for item in snapshot.get("snapshots") or []]
            if not totals:
                continue
            avg_total = sum(totals) / len(totals)
            used = sum(
                pod_card_seconds(pod) for pod in ci_pods if pod.get("cluster") == cluster
            ) / 3600
            capacity_hours = avg_total * hours
            utilization.append(
                {
                    "cluster": cluster,
                    "card_hours": round(used, 2),
                    "avg_total_cards": round(avg_total, 1),
                    "utilization": round(used / capacity_hours * 100, 1) if capacity_hours else 0.0,
                }
            )

    if args.json:
        dump_json({"window_hours": round(hours, 2), "total_card_hours": round(total_card_hours, 2), "stats": stats, "utilization": utilization})
        return 0

    rows = []
    for item in stats:
        share = item["card_hours"] / total_card_hours * 100 if total_card_hours else 0
        rows.append(
            [clip(item["group"], 60), str(item["pods"]), str(item["cards"]), f"{item['card_hours']:.2f}", f"{share:.1f}%"]
        )
    by_name = {"repo": "仓库", "cluster": "集群", "source": "来源", "job": "Job"}[args.by]
    print_table([by_name, "Pod 数", "NPU 卡数", "卡时(h)", "占比"], rows)
    note(
        f"总计 {total_card_hours:.2f} 卡时 / 窗口 {hours:.2f}h / 统计 {len(ci_pods)} 个 CI pod"
        f"（{to_api(start)} ~ {to_api(end)} UTC）"
    )

    if utilization:
        print()
        print_table(
            ["集群", "已用卡时", "平均总卡数", "利用率"],
            [
                [item["cluster"], f"{item['card_hours']:.2f}", f"{item['avg_total_cards']:.1f}", f"{item['utilization']:.1f}%"]
                for item in utilization
            ],
        )
    return 0


# --------------------------------------------------------------------------- 入口


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phq",
        description="pod-history-api 查询工具（Pod 生命周期 / AtomGit 分页 / 集群卡数 / 卡时统计）",
        epilog="示例: python pod_history_cli.py pods --start 2026-11-18T01:00:00Z --end 2026-11-18T02:00:00Z --cluster sh-001",
    )
    add_common_args(parser)
    subparsers = parser.add_subparsers(dest="command", required=True)

    health = subparsers.add_parser("health", help="健康检查")
    add_common_args(health, suppress=True)
    health.add_argument("--json", action="store_true", help="输出原始 JSON")
    health.set_defaults(func=cmd_health)

    pods = subparsers.add_parser("pods", help="Pod 生命周期查询")
    add_common_args(pods, suppress=True)
    add_query_args(pods)
    pods.add_argument("--pr", help="按 workflow_ref 中的 PR 号过滤（客户端过滤），如 21630")
    pods.add_argument("--ci-only", dest="ci_only", action="store_true", help="只看 CI job pod")
    pods.set_defaults(func=cmd_pods)

    atomgit = subparsers.add_parser("atomgit", help="AtomGit CI 查询（分页）")
    add_common_args(atomgit, suppress=True)
    add_query_args(atomgit)
    atomgit.add_argument("--limit", type=int, default=1000, help="每页条数 1~5000（默认 1000）")
    atomgit.add_argument("--offset", type=int, default=0, help="偏移量（默认 0）")
    atomgit.add_argument("--all", action="store_true", help="自动翻页直到取完（受 --max-pages 限制）")
    atomgit.add_argument("--max-pages", dest="max_pages", type=int, default=50, help="自动翻页页数上限（默认 50）")
    atomgit.add_argument("--pr", help="按 workflow_ref 中的 PR 号过滤")
    atomgit.add_argument("--ci-only", dest="ci_only", action="store_true", help="只看 CI job pod")
    atomgit.set_defaults(func=cmd_atomgit)

    capacity = subparsers.add_parser("capacity", help="集群卡数快照")
    add_common_args(capacity, suppress=True)
    capacity.add_argument("--cluster", help="集群过滤，如 sh-001")
    capacity.add_argument("--start", help="区间起点（需与 --end 同时提供）")
    capacity.add_argument("--end", help="区间终点（需与 --start 同时提供）")
    capacity.add_argument("--details", action="store_true", help="展示节点明细")
    capacity.add_argument("--json", action="store_true", help="输出原始 JSON")
    capacity.set_defaults(func=cmd_capacity)

    stats = subparsers.add_parser("stats", help="NPU 卡时 / 利用率统计")
    add_common_args(stats, suppress=True)
    add_query_args(stats)
    stats.add_argument("--by", choices=("repo", "cluster", "source", "job"), default="repo", help="统计维度（默认 repo）")
    stats.add_argument("--pr", help="只统计指定 PR")
    stats.add_argument("--utilization", action="store_true", help="额外计算各集群利用率（会调用卡数快照接口）")
    stats.set_defaults(func=cmd_stats)

    return parser


def normalize_argv(argv: list[str]) -> list[str]:
    """把 `--start -1h` 这种相对时间合并成 `--start=-1h`，否则会被 argparse 当成选项。"""
    result: list[str] = []
    for token in argv:
        if (
            result
            and result[-1] in ("--start", "--end")
            and re.fullmatch(r"-\d+(?:\.\d+)?[smhd]", token)
        ):
            result[-1] = f"{result[-1]}={token}"
        else:
            result.append(token)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(normalize_argv(list(sys.argv[1:] if argv is None else argv)))
    client = PodHistoryClient(args.base_url, timeout=args.timeout, verify=args.verify)
    try:
        return args.func(client, args)
    except ApiError as error:
        note(f"错误: {error}")
        return 1
    except KeyboardInterrupt:
        note("已中断")
        return 130


if __name__ == "__main__":
    sys.exit(main())
