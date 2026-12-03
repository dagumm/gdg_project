"""이벤트 로그 API(F-09). DB 없이 돌도록 저장 함수를 바꿔 끼운다."""
from fastapi.testclient import TestClient

from app.events import to_grid
from app.main import app, get_event_store

client = TestClient(app)
SID = "s-12345678"
saved: list = []


def ok_store():
    saved.clear()
    return lambda events: saved.extend(events)


def broken_store():
    def store(events):
        raise RuntimeError("db down")
    return store


def post(events, store=ok_store):
    app.dependency_overrides[get_event_store] = store
    try:
        return client.post("/v1/events", json={"events": events})
    finally:
        app.dependency_overrides.clear()


def test_accepts_spec_events():
    r = post([
        {"name": "app_open", "session_id": SID, "lang": "ko", "geo": "granted"},
        {"name": "results_shown", "session_id": SID, "screen": "home", "count": 16, "ms": 820},
        {"name": "empty_result", "session_id": SID, "screen": "home", "lat": 37.5901, "lon": 127.0456},
        {"name": "situation_click", "session_id": SID, "situation": "text", "fallback": False},
        {"name": "card_open", "session_id": SID, "place_id": "lib-58", "rank": 1},
        {"name": "navigate_click", "session_id": SID, "place_id": "lib-58", "map_app": "kakao"},
    ])
    assert r.status_code == 202
    assert r.json() == {"accepted": 6}
    assert saved[1].props() == {"screen": "home", "count": 16, "ms": 820}
    assert saved[4].place_id == "lib-58" and saved[4].props() == {"rank": 1}


def test_empty_result_stores_grid_not_exact_location():
    post([{"name": "empty_result", "session_id": SID, "screen": "home", "lat": 37.5901, "lon": 127.0456}])
    props = saved[0].props()
    assert "lat" not in props and "lon" not in props
    assert (props["grid_lat"], props["grid_lon"]) == to_grid(37.5901, 127.0456)


def test_grid_groups_nearby_points():
    # 몇 m 떨어진 두 점은 같은 칸, 1km 떨어진 점은 다른 칸
    assert to_grid(37.59010, 127.04560) == to_grid(37.59015, 127.04565)
    assert to_grid(37.59010, 127.04560) != to_grid(37.60010, 127.04560)


def test_unknown_event_rejected():
    assert post([{"name": "lang_change", "session_id": SID, "lang": "en"}]).status_code == 422


def test_missing_required_value():
    assert post([{"name": "navigate_click", "session_id": SID, "place_id": "lib-58"}]).status_code == 422


def test_no_free_text_or_stray_location():
    r = post([{"name": "situation_click", "session_id": SID, "situation": "text", "text": "따뜻한 곳"}])
    assert r.status_code == 422
    r = post([{"name": "app_open", "session_id": SID, "lang": "ko", "geo": "granted", "lat": 37.58}])
    assert r.status_code == 422


def test_bad_session_and_batch_limits():
    assert post([{"name": "card_open", "session_id": "x", "place_id": "a"}]).status_code == 422
    assert post([]).status_code == 422
    many = [{"name": "card_open", "session_id": SID, "place_id": "a"}] * 21
    assert post(many).status_code == 422


def test_db_error_returns_503_without_crash():
    r = post([{"name": "card_open", "session_id": SID, "place_id": "a"}], store=broken_store)
    assert r.status_code == 503
    assert r.json() == {"accepted": 0}


def test_metrics_count_events():
    post([{"name": "card_open", "session_id": SID, "place_id": "a"}])
    assert 'app_events_total{name="card_open"}' in client.get("/metrics").text
