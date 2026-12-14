"""HTTP 메트릭(F-12): 라우트 모양으로 세고, 헬스체크는 세지 않는다."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _count(body: str, needle: str) -> float:
    for line in body.splitlines():
        if line.startswith(needle):
            return float(line.rsplit(" ", 1)[1])
    return 0.0


def test_counts_by_route_template_not_real_path():
    key = 'http_requests_total{method="POST",route="/v1/events",status="422"}'
    before = _count(client.get("/metrics").text, key)
    client.post("/v1/events", json={"events": []})  # DB 없이도 되는 422 요청
    after = _count(client.get("/metrics").text, key)
    assert after == before + 1


def test_unknown_path_is_one_label():
    client.get("/nope/123")
    client.get("/nope/456")
    body = client.get("/metrics").text
    assert 'route="unmatched"' in body
    assert "/nope/123" not in body


def test_health_and_metrics_not_counted():
    client.get("/healthz")
    body = client.get("/metrics").text
    assert 'route="/healthz"' not in body
    assert 'route="/metrics"' not in body
