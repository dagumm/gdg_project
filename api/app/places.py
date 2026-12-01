"""장소 데이터 로드, 거리 계산, 이용 상태 판정(간이 버전).

지금은 GeoJSON 파일을 메모리에 올려 쓴다. DB(PostGIS)로 옮길 때
`load_places`와 `nearby`만 바꾸면 API 응답 형식은 그대로 유지된다.

TODO(F-05): 공휴일, 격주 휴관(closed_rule), 한파특보 운영시간 반영
"""
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WALK_M_PER_MIN = 67  # 분속 67m
DETOUR = 1.3  # 직선거리 → 걷는 거리 보정
CLOSING_SOON_MIN = 30

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "places.geojson"


def load_places(path: Path = DATA_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        fc = json.load(f)
    places = []
    for feat in fc["features"]:
        p = dict(feat["properties"])
        p["lon"], p["lat"] = feat["geometry"]["coordinates"]
        places.append(p)
    return places


def distance_m(lat1, lon1, lat2, lon2) -> float:
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def walk_minutes(dist_m: float) -> int:
    return max(1, math.ceil(dist_m * DETOUR / WALK_M_PER_MIN))


def _to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def judge(place: dict, now: datetime) -> tuple[str, str | None]:
    """이용 상태와 닫는 시각을 돌려준다.

    상태: always / open / closing_soon / closed / check
    """
    conf = place.get("hours_confidence")
    if conf == "always":
        return "always", None
    if conf == "unknown":
        return "check", None
    day = DAYS[now.weekday()]
    if conf == "weekend_unverified" and day in ("sat", "sun"):
        return "check", None

    cur = now.hour * 60 + now.minute
    for start, end in (place.get("hours") or {}).get(day, []):
        s, e = _to_min(start), _to_min(end)
        if s <= cur < e:
            if e - cur <= CLOSING_SOON_MIN:
                return "closing_soon", end
            return "open", end
    return "closed", None


CONF_RANK = {"data": 0, "always": 0, "llm": 1, "type_default": 2}


def to_card(place: dict, dist: float, status: str, closes_at: str | None) -> dict:
    return {
        "id": place["id"],
        "name": place["name"],
        "name_en": place.get("name_en"),
        "category": place["category"],
        "indoor": place["indoor"],
        "lat": place["lat"],
        "lon": place["lon"],
        "walk_min": walk_minutes(dist),
        "status": status,
        "closes_at": closes_at,
        "hours_confidence": place.get("hours_confidence"),
        "access": place.get("access"),
        "amenities": place.get("amenities") or [],
    }


def nearby(places, lat, lon, walk_min=5, now=None, include_all=False) -> list[dict]:
    now = now or datetime.now(KST)
    max_dist = walk_min * WALK_M_PER_MIN / DETOUR
    cards = []
    for p in places:
        d = distance_m(lat, lon, p["lat"], p["lon"])
        if d > max_dist:
            continue
        status, closes_at = judge(p, now)
        if not include_all and status in ("closed", "check"):
            continue
        cards.append(to_card(p, d, status, closes_at))
    cards.sort(
        key=lambda c: (
            c["walk_min"],
            not c["indoor"],
            CONF_RANK.get(c["hours_confidence"], 3),
            -(_to_min(c["closes_at"]) if c["closes_at"] else 24 * 60),
        )
    )
    return cards


def detail(place: dict, now=None) -> dict:
    now = now or datetime.now(KST)
    status, closes_at = judge(place, now)
    card = to_card(place, 0, status, closes_at)
    card.pop("walk_min")
    card.update(
        {
            "address": place.get("address"),
            "hours": place.get("hours"),
            "raw_hours": place.get("raw_hours"),
            "closed_rule": place.get("closed_rule"),
            "holiday_closed": place.get("holiday_closed"),
            "seat_type": place.get("seat_type"),
            "source": place.get("source"),
            "notes": place.get("notes"),
        }
    )
    return card
