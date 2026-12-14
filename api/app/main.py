import os
from datetime import datetime
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field, model_validator

from . import accounts as A
from . import edits as ED
from . import events as E
from . import places as P
from .http_metrics import HttpMetrics
from .llm import get_gateway
from .prefs import PREFS
from .ratelimit import limit
from .recommend import recommend

app = FastAPI(title="Free Seat API", version="0.1.0")

# 프론트엔드에서 호출할 수 있게 허용할 주소. 서버에서는 CORS_ORIGINS로 실제 도메인을 넣는다
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(HttpMetrics)  # 요청 수·응답 시간(F-12)
app.include_router(A.router)  # 계정·저장한 장소(12/14)
app.include_router(ED.router)  # 정보 수정 제안·사진(12/14)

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


@app.get("/v1/places/nearby", dependencies=[Depends(limit("places", "RATE_DEFAULT", 60))])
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
    return {"data_updated_at": P.data_updated_at(), "cold_alert": P.cold_alert_active(), "places": cards}


@app.get("/v1/places/{place_id}", dependencies=[Depends(limit("detail", "RATE_DEFAULT", 60))])
def place_detail(place_id: str, lang: str = "ko", at: str | None = None):
    place = P.get_place(place_id)
    if not place:
        raise HTTPException(404, "place not found")
    out = P.detail(place, _parse_at(at))
    out.update(ED.extras_or_empty(place_id))  # 승인된 내부 사진·한 줄 코멘트
    return out


class RecommendIn(BaseModel):
    lat: float
    lon: float
    lang: Literal["ko", "en"] = "ko"
    situation: Literal["quick_sit", "study", "warm_up"] | None = None
    text: str | None = Field(default=None, max_length=200)
    prefs: list[str] = []
    at: str | None = Field(default=None, description="테스트용 시각, 예: 2026-12-02T14:00")

    @model_validator(mode="after")
    def one_input(self):
        if bool(self.situation) == bool(self.text and self.text.strip()):
            raise ValueError("situation 또는 text 중 하나만 보내 주세요")
        return self


@app.post("/v1/recommend", dependencies=[Depends(limit("recommend", "RATE_RECOMMEND", 10))])
def post_recommend(body: RecommendIn):
    prefs = _parse_prefs(",".join(body.prefs)) if body.prefs else ()
    return recommend(
        lat=body.lat, lon=body.lon, now=_parse_at(body.at) or datetime.now(P.KST),
        search=P.nearby, gateway=get_gateway(), lang=body.lang,
        situation=body.situation, text=body.text, prefs=prefs,
    )


def get_event_store():
    return lambda events: E.save(P.pool(), events)


@app.post("/v1/events", status_code=202, dependencies=[Depends(limit("events", "RATE_DEFAULT", 60))])
def post_events(body: E.EventsIn, response: Response, store=Depends(get_event_store)):
    if not E.record(body.events, store):
        response.status_code = 503
        return {"accepted": 0}
    return {"accepted": len(body.events)}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
