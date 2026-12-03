from datetime import datetime

from fastapi.testclient import TestClient

from app import places as P
from app.main import app

client = TestClient(app)
ANAM = (37.5863, 127.0292)  # 안암역


def test_health():
    assert client.get("/healthz").json() == {"ok": True}


def test_nearby_returns_sorted_open_places():
    r = client.get(
        "/v1/places/nearby",
        params={"lat": ANAM[0], "lon": ANAM[1], "at": "2026-12-02T14:00"},
    )
    body = r.json()
    assert r.status_code == 200
    walks = [p["walk_min"] for p in body["places"]]
    assert walks == sorted(walks)
    assert all(p["walk_min"] <= 5 for p in body["places"])
    assert all(p["status"] not in ("closed", "check") for p in body["places"])


def test_judge_open_closing_closed():
    place = {"hours_confidence": "data", "hours": {"wed": [["09:00", "22:00"]]}}
    wed = lambda h, m: datetime(2026, 12, 2, h, m, tzinfo=P.KST)  # 수요일
    assert P.judge(place, wed(14, 0)) == ("open", "22:00")
    assert P.judge(place, wed(21, 40)) == ("closing_soon", "22:00")
    assert P.judge(place, wed(23, 0)) == ("closed", None)


def test_detail_404():
    assert client.get("/v1/places/nope").status_code == 404


def test_events_saved_to_db():
    with P.pool().connection() as conn:
        before = conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"]
    r = client.post("/v1/events", json={"events": [
        {"name": "card_open", "session_id": "test-db-0001", "place_id": "lib-58", "rank": 2},
    ]})
    assert r.status_code == 202
    with P.pool().connection() as conn:
        row = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 1").fetchone()
        after = conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"]
    assert after == before + 1
    assert row["name"] == "card_open" and row["props"] == {"rank": 2}
