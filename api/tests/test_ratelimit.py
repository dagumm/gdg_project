"""호출 제한 단위 테스트. DB·Redis 없이 돈다."""
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app import ratelimit as R


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(R, "_redis", None)
    monkeypatch.setattr(R, "_redis_tried", True)  # Redis를 쓰지 않고 메모리로 센다
    R._mem.clear()


def make_app():
    app = FastAPI()

    @app.get("/x", dependencies=[Depends(R.limit("x", "RATE_TEST", 3))])
    def x():
        return {"ok": True}

    return TestClient(app)


def test_blocks_after_limit_with_retry_after():
    c = make_app()
    codes = [c.get("/x").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    r = c.get("/x")
    assert 1 <= int(r.headers["retry-after"]) <= 60


def test_each_ip_counted_separately():
    c = make_app()
    for _ in range(3):
        assert c.get("/x", headers={"x-forwarded-for": "1.1.1.1"}).status_code == 200
    assert c.get("/x", headers={"x-forwarded-for": "1.1.1.1"}).status_code == 429
    assert c.get("/x", headers={"x-forwarded-for": "2.2.2.2"}).status_code == 200


def test_uses_last_forwarded_address():
    c = make_app()  # 접속자가 가짜 값을 앞에 붙여도 마지막(프록시가 본 값)으로 센다
    for i in range(3):
        c.get("/x", headers={"x-forwarded-for": f"9.9.9.{i}, 3.3.3.3"})
    assert c.get("/x", headers={"x-forwarded-for": "8.8.8.8, 3.3.3.3"}).status_code == 429


def test_zero_disables(monkeypatch):
    monkeypatch.setenv("RATE_TEST", "0")
    c = make_app()
    assert all(c.get("/x").status_code == 200 for _ in range(20))


def test_new_window_resets(monkeypatch):
    c = make_app()
    now = [1_000_000.0]
    monkeypatch.setattr(R.time, "time", lambda: now[0])
    for _ in range(3):
        c.get("/x")
    assert c.get("/x").status_code == 429
    now[0] += 61
    assert c.get("/x").status_code == 200
