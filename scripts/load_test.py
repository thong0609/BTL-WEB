"""Standalone async HTTP load generator for public Catalog and Gateway endpoints.

By default this script refuses non-local hosts to protect deployed demo instances;
pass ``--allow-remote`` explicitly when authorized to test a staging/demo target.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from urllib.parse import urlparse

import httpx

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

SCENARIOS: dict[str, tuple[str, ...]] = {
    "catalog-list": (
        "/api/v1/categories",
        "/api/v1/products?page=1&pageSize=20",
    ),
    "catalog-search": (
        "/api/v1/products?q=ban+phim",
        "/api/v1/products/suggest?q=chuot",
    ),
    "catalog-facets": (
        "/api/v1/products/facets",
        "/api/v1/products?page=1&pageSize=20&sort=PRICE_ASC",
    ),
    "mixed": (
        "/api/v1/categories",
        "/api/v1/products?page=1&pageSize=20",
        "/api/v1/products/facets",
        "/api/v1/products/suggest?q=ban+phim",
    ),
}


@dataclass(frozen=True)
class LoadSummary:
    scenario: str
    base_url: str
    concurrency: int
    total_requests: int
    succeeded: int
    failed: int
    error_rate_percent: float
    duration_seconds: float
    requests_per_second: float
    min_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    status_counts: dict[str, int]


def percentile(sorted_values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile for a non-empty sorted sequence (0 < p <= 100)."""
    if not sorted_values:
        return 0.0
    if p <= 0:
        return sorted_values[0]
    if p >= 100:
        return sorted_values[-1]
    index = max(0, math.ceil((p / 100.0) * len(sorted_values)) - 1)
    return sorted_values[index]


def validate_target_url(base_url: str, *, allow_remote: bool = False) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("base_url must be an http:// or https:// origin")
    if parsed.username or parsed.password:
        raise ValueError("base_url must not embed credentials")
    if not allow_remote and parsed.hostname.lower() not in LOCAL_HOSTS:
        raise ValueError(
            "Refusing to run load test against a non-local host without --allow-remote"
        )
    return base_url.rstrip("/")


def summarize_results(
    *,
    scenario: str,
    base_url: str,
    concurrency: int,
    latencies_ms: Sequence[float],
    status_counts: Counter[str],
    succeeded: int,
    failed: int,
    duration_seconds: float,
) -> LoadSummary:
    ordered = sorted(latencies_ms)
    total = succeeded + failed
    safe_duration = max(duration_seconds, 1e-6)
    error_rate = (failed / total * 100.0) if total else 0.0
    return LoadSummary(
        scenario=scenario,
        base_url=base_url,
        concurrency=concurrency,
        total_requests=total,
        succeeded=succeeded,
        failed=failed,
        error_rate_percent=round(error_rate, 2),
        duration_seconds=round(duration_seconds, 3),
        requests_per_second=round(total / safe_duration, 2),
        min_ms=round(ordered[0], 2) if ordered else 0.0,
        p50_ms=round(percentile(ordered, 50), 2),
        p95_ms=round(percentile(ordered, 95), 2),
        p99_ms=round(percentile(ordered, 99), 2),
        max_ms=round(ordered[-1], 2) if ordered else 0.0,
        status_counts=dict(sorted(status_counts.items())),
    )


async def run_load_test(
    *,
    base_url: str,
    scenario: str = "mixed",
    concurrency: int = 10,
    total_requests: int = 100,
    timeout_seconds: float = 10.0,
    allow_remote: bool = False,
    transport: httpx.AsyncBaseTransport | None = None,
) -> LoadSummary:
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario '{scenario}'; choose from {', '.join(SCENARIOS)}")
    if concurrency < 1 or total_requests < 1:
        raise ValueError("concurrency and total_requests must be >= 1")

    origin = validate_target_url(base_url, allow_remote=allow_remote)
    paths = SCENARIOS[scenario]
    queue: asyncio.Queue[str] = asyncio.Queue()
    for i in range(total_requests):
        queue.put_nowait(paths[i % len(paths)])

    latencies_ms: list[float] = []
    status_counts: Counter[str] = Counter()
    succeeded = 0
    failed = 0

    limits = httpx.Limits(max_connections=max(concurrency, 20))
    async with httpx.AsyncClient(
        base_url=origin,
        timeout=httpx.Timeout(timeout_seconds),
        limits=limits,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    ) as client:

        async def worker() -> None:
            nonlocal succeeded, failed
            while True:
                try:
                    path = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                started = time.perf_counter()
                try:
                    response = await client.get(path)
                    elapsed_ms = (time.perf_counter() - started) * 1000.0
                    latencies_ms.append(elapsed_ms)
                    status_counts[str(response.status_code)] += 1
                    if 200 <= response.status_code < 400:
                        succeeded += 1
                    else:
                        failed += 1
                except httpx.HTTPError as exc:
                    elapsed_ms = (time.perf_counter() - started) * 1000.0
                    latencies_ms.append(elapsed_ms)
                    status_counts[type(exc).__name__] += 1
                    failed += 1
                finally:
                    queue.task_done()

        started_all = time.perf_counter()
        workers = [asyncio.create_task(worker()) for _ in range(min(concurrency, total_requests))]
        await asyncio.gather(*workers)
        duration = time.perf_counter() - started_all

    return summarize_results(
        scenario=scenario,
        base_url=origin,
        concurrency=concurrency,
        latencies_ms=latencies_ms,
        status_counts=status_counts,
        succeeded=succeeded,
        failed=failed,
        duration_seconds=duration,
    )


def format_markdown_row(summary: LoadSummary) -> str:
    return (
        f"| `{summary.scenario}` | {summary.concurrency} users / {summary.total_requests} req "
        f"| {summary.p50_ms:.2f} ms | {summary.p95_ms:.2f} ms "
        f"| {summary.requests_per_second:.2f} | {summary.error_rate_percent:.2f}% |"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), default="mixed")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--requests", type=int, default=100, dest="total_requests")
    parser.add_argument("--timeout", type=float, default=10.0, dest="timeout_seconds")
    parser.add_argument("--allow-remote", action="store_true")
    parser.add_argument("--format", choices=["text", "markdown", "json"], default="text")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    summary = asyncio.run(
        run_load_test(
            base_url=args.base_url,
            scenario=args.scenario,
            concurrency=args.concurrency,
            total_requests=args.total_requests,
            timeout_seconds=args.timeout_seconds,
            allow_remote=args.allow_remote,
        )
    )
    if args.format == "json":
        print(json.dumps(asdict(summary), indent=2))
    elif args.format == "markdown":
        print("| Kịch bản | Cấu hình tải | Trung vị (p50) | Phân vị 95 (p95) | RPS | Tỉ lệ lỗi |")
        print("| --- | --- | --- | --- | --- | --- |")
        print(format_markdown_row(summary))
    else:
        print(
            f"Scenario={summary.scenario} concurrency={summary.concurrency} "
            f"requests={summary.total_requests} ok={summary.succeeded} fail={summary.failed} "
            f"p50={summary.p50_ms:.2f}ms p95={summary.p95_ms:.2f}ms p99={summary.p99_ms:.2f}ms "
            f"rps={summary.requests_per_second:.2f} error_rate={summary.error_rate_percent:.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
