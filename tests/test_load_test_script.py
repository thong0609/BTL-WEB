"""Unit tests for the standalone Catalog/Gateway load test script."""

import asyncio
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import load_test  # noqa: E402

from commerce_gateway.main import create_app as create_gateway_app  # noqa: E402
from commerce_gateway.settings import Settings as GatewaySettings  # noqa: E402


def test_percentile_handles_empty_single_and_ranked_sequences() -> None:
    assert load_test.percentile([], 95) == 0.0
    assert load_test.percentile([12.5], 50) == 12.5
    values = [float(i) for i in range(1, 101)]
    assert load_test.percentile(values, 50) == 50.0
    assert load_test.percentile(values, 95) == 95.0
    assert load_test.percentile(values, 99) == 99.0


def test_validate_target_url_blocks_remote_hosts_by_default() -> None:
    assert load_test.validate_target_url("http://127.0.0.1:3000/") == "http://127.0.0.1:3000"
    assert load_test.validate_target_url("http://localhost:3100") == "http://localhost:3100"

    with pytest.raises(ValueError, match="non-local"):
        load_test.validate_target_url("https://shop.example.com")

    assert (
        load_test.validate_target_url("https://shop.example.com/", allow_remote=True)
        == "https://shop.example.com"
    )

    with pytest.raises(ValueError, match="credentials"):
        load_test.validate_target_url("http://user:pass@127.0.0.1:3000")


def test_run_load_test_measures_gateway_catalog_scenario_and_tracks_errors() -> None:
    def upstream(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/categories":
            return httpx.Response(200, json={"items": [], "page": 1, "pageSize": 20, "total": 0})
        if request.url.path == "/api/v1/products":
            return httpx.Response(200, json={"items": [], "page": 1, "pageSize": 20, "total": 0})
        if request.url.path == "/api/v1/products/facets":
            return httpx.Response(200, json={"facets": []})
        if request.url.path == "/api/v1/products/suggest":
            return httpx.Response(200, json={"items": []})
        return httpx.Response(404, json={"code": "NOT_FOUND", "message": "missing"})

    gateway = create_gateway_app(
        GatewaySettings(_env_file=None),
        transport=httpx.MockTransport(upstream),
    )

    async def exercise() -> load_test.LoadSummary:
        async with gateway.router.lifespan_context(gateway):
            transport = httpx.ASGITransport(app=gateway)
            return await load_test.run_load_test(
                base_url="http://127.0.0.1:3000",
                scenario="mixed",
                concurrency=5,
                total_requests=20,
                transport=transport,
            )

    summary = asyncio.run(exercise())
    assert summary.total_requests == 20
    assert summary.succeeded == 20
    assert summary.failed == 0
    assert summary.error_rate_percent == 0.0
    assert summary.p50_ms <= summary.p95_ms <= summary.p99_ms <= summary.max_ms
    assert summary.status_counts == {"200": 20}
    row = load_test.format_markdown_row(summary)
    assert "`mixed`" in row and "0.00%" in row


def test_run_load_test_counts_http_and_transport_failures() -> None:
    calls = 0

    def flaky(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls % 3 == 0:
            raise httpx.ReadTimeout("timeout", request=request)
        if calls % 2 == 0:
            return httpx.Response(503, json={"code": "DEPENDENCY_UNAVAILABLE"})
        return httpx.Response(200, json={"items": []})

    summary = asyncio.run(
        load_test.run_load_test(
            base_url="http://127.0.0.1:3000",
            scenario="catalog-list",
            concurrency=2,
            total_requests=6,
            transport=httpx.MockTransport(flaky),
        )
    )
    assert summary.total_requests == 6
    assert summary.succeeded + summary.failed == 6
    assert summary.failed > 0
    assert summary.error_rate_percent > 0.0
    assert "ReadTimeout" in summary.status_counts
