"""Health va Prometheus /metrics endpointlari (client fixture conftest'da)."""

from fastapi.testclient import TestClient


def test_health_has_db_and_bots(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert "ok" in body
    assert "db" in body     # DB holati (up/down)
    assert "bots" in body   # sozlangan bot soni


def test_metrics_endpoint_prometheus_format(client: TestClient):
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    body = r.text
    # Bizning metrikalar mavjud
    assert "vectorguard_join_requests_total" in body
    assert "vectorguard_verify_total" in body
    assert "vectorguard_slide_ms" in body


def test_metrics_reflect_increment(client: TestClient):
    from vectorguard.core.metrics import verify_total

    verify_total.labels(result="success").inc()
    body = client.get("/metrics").text
    # success label bilan qator bor
    assert 'vectorguard_verify_total{result="success"}' in body
