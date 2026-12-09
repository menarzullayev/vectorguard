"""Health (public port) and Prometheus /metrics (ops port, 0007 monitoring)."""

import httpx2

from vectorguard.shared.infrastructure.monitoring.ops import build_ops_app


def _ops() -> httpx2.AsyncClient:
    app = build_ops_app(lambda: None)
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://ops")


async def test_health_has_db_and_bots(client: httpx2.AsyncClient):
    r = await client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert "ok" in body
    assert "db" in body  # DB holati (up/down)
    assert "bots" in body  # sozlangan bot soni


async def test_metrics_endpoint_prometheus_format():
    async with _ops() as ops:
        r = await ops.get("/metrics")
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    body = r.text
    # Bizning metrikalar mavjud
    assert "vectorguard_join_requests_total" in body
    assert "vectorguard_verify_total" in body
    assert "vectorguard_slide_ms" in body


async def test_metrics_reflect_increment():
    from vectorguard.shared.infrastructure.core.metrics import verify_total

    verify_total.labels(result="success").inc()
    async with _ops() as ops:
        body = (await ops.get("/metrics")).text
    # success label bilan qator bor
    assert 'vectorguard_verify_total{result="success"}' in body
