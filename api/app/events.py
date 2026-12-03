"""이벤트 로그(F-09). 기능 명세서의 이벤트만 받아 events 테이블에 쌓는다.

개인정보는 남기지 않는다.
- 기기 구분은 앱이 만든 임의 session_id만 쓴다. IP는 저장하지 않는다.
- empty_result의 좌표는 받자마자 250m 격자 중심으로 바꾸고, 원래 좌표는 저장하지 않는다.
- 자유 입력 글자는 받지 않는다.
성공 지표: 길찾기 전환율(navigate_click / card_open), 첫 카드까지 시간(results_shown.ms),
결과 0건 비율(empty_result / results_shown).
"""
import math
from typing import Literal

from prometheus_client import Counter
from pydantic import BaseModel, ConfigDict, Field, model_validator
from psycopg.types.json import Jsonb

EVENTS = Counter("app_events_total", "받은 이벤트 수", ["name"])
DROPPED = Counter("app_events_dropped_total", "DB 오류로 저장 못 한 이벤트 수")

GRID_M = 250
M_PER_DEG_LAT = 111_320
REF_LAT = 37.59  # 성북·동대문 기준 위도. 격자가 위치마다 흔들리지 않게 고정

EventName = Literal[
    "app_open", "results_shown", "empty_result",
    "situation_click", "card_open", "navigate_click",
]

# 이벤트별로 받는 값: True = 꼭 필요, False = 있어도 되고 없어도 됨. 여기 없는 값은 거절
FIELDS: dict[str, dict[str, bool]] = {
    "app_open": {"lang": True, "geo": True},
    "results_shown": {"screen": True, "count": True, "ms": False},
    "empty_result": {"screen": True, "lat": True, "lon": True},
    "situation_click": {"situation": True, "fallback": False},
    "card_open": {"place_id": True, "rank": False},
    "navigate_click": {"place_id": True, "map_app": True},
}
ALL_FIELDS = ("lang", "geo", "screen", "count", "ms", "lat", "lon",
              "situation", "fallback", "place_id", "rank", "map_app")


def to_grid(lat: float, lon: float) -> tuple[float, float]:
    """좌표를 250m 격자 칸의 중심으로 바꾼다."""
    dlat = GRID_M / M_PER_DEG_LAT
    dlon = GRID_M / (M_PER_DEG_LAT * math.cos(math.radians(REF_LAT)))
    glat = (math.floor(lat / dlat) + 0.5) * dlat
    glon = (math.floor(lon / dlon) + 0.5) * dlon
    return round(glat, 5), round(glon, 5)


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: EventName
    session_id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")
    lang: Literal["ko", "en"] | None = None
    geo: Literal["granted", "denied", "prompt"] | None = None
    screen: Literal["home", "recommend"] | None = None
    count: int | None = Field(default=None, ge=0, le=100)
    ms: int | None = Field(default=None, ge=0, le=60_000)
    lat: float | None = Field(default=None, ge=33, le=39)
    lon: float | None = Field(default=None, ge=124, le=132)
    situation: Literal["quick_sit", "study", "warm_up", "text"] | None = None
    fallback: bool | None = None
    place_id: str | None = Field(default=None, max_length=64)
    rank: int | None = Field(default=None, ge=1, le=100)
    map_app: Literal["kakao", "naver", "google", "other"] | None = None

    @model_validator(mode="after")
    def check_fields(self):
        spec = FIELDS[self.name]
        missing = [f for f, req in spec.items() if req and getattr(self, f) is None]
        extra = [f for f in ALL_FIELDS if f not in spec and getattr(self, f) is not None]
        if missing:
            raise ValueError(f"{self.name}에 필요한 값: {', '.join(missing)}")
        if extra:
            raise ValueError(f"{self.name}에 보내지 않는 값: {', '.join(extra)}")
        return self

    def props(self) -> dict:
        """DB에 넣을 속성. 좌표는 격자로만, place_id는 별도 컬럼."""
        out = {f: getattr(self, f) for f in FIELDS[self.name]
               if f not in ("lat", "lon", "place_id") and getattr(self, f) is not None}
        if self.lat is not None and self.lon is not None:
            out["grid_lat"], out["grid_lon"] = to_grid(self.lat, self.lon)
        return out


class EventsIn(BaseModel):
    events: list[Event] = Field(min_length=1, max_length=20)


def save(pool, events: list[Event]) -> None:
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO events (name, session_id, place_id, props) VALUES (%s, %s, %s, %s)",
                [(e.name, e.session_id, e.place_id, Jsonb(e.props())) for e in events],
            )


def record(events: list[Event], store) -> bool:
    """저장에 성공하면 True. 실패해도 예외를 올리지 않는다(이벤트 때문에 앱이 깨지면 안 된다)."""
    try:
        store(events)
    except Exception:
        DROPPED.inc(len(events))
        return False
    for e in events:
        EVENTS.labels(e.name).inc()
    return True
