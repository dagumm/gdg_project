from datetime import datetime

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import places as P
from .prefs import PREFS

app = FastAPI(title="Free Seat API", version="0.1.0")

# 프론트엔드 개발 서버(Vite)에서 호출할 수 있게 허용
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_UPDATED_AT = "2026-11-27T04:00:00+09:00"  # TODO(F-11): 파이프라인 성공 시각으로 교체


def _parse_at(at: str | None) -> datetime | None:
    if not at:
        return None
    dt = datetime.fromisoformat(at)
    return dt if dt.tzinfo else dt.replace(tzinfo=P.KST)


def _parse_prefs(prefs: str | None) -> tuple[str, ...]:
    if not prefs:
        return ()
    items = tuple(p.strip() for p in prefs.split(",") if p.strip())
    unknown = [p for p in items if p not in PREFS]
    if unknown:
        raise HTTPException(400, f"unknown prefs: {', '.join(unknown)} (allowed: {', '.join(PREFS)})")
    return items


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/readyz")
def readyz():
    return {"ok": True, "places": P.count_places()}


@app.get("/v1/places/nearby")
def places_nearby(
    lat: float,
    lon: float,
    walk_min: int = Query(5, ge=1, le=20),
    lang: str = "ko",
    include_all: bool = False,
    prefs: str | None = Query(None, description="선호 조건, 쉼표로 구분: indoor,quiet,backrest,long_stay"),
    at: str | None = Query(None, description="테스트용 시각, 예: 2026-12-02T14:00"),
):
    pref_list = _parse_prefs(prefs)
    cards = P.nearby(lat, lon, walk_min, _parse_at(at), include_all, pref_list)
    return {"data_updated_at": DATA_UPDATED_AT, "cold_alert": P.cold_alert_active(), "places": cards}


@app.get("/v1/places/{place_id}")
def place_detail(place_id: str, lang: str = "ko", at: str | None = None):
    place = P.get_place(place_id)
    if not place:
        raise HTTPException(404, "place not found")
    return P.detail(place, _parse_at(at))
