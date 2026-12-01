"""장소 조회(PostgreSQL + PostGIS), 거리 계산, 이용 상태 판정(간이 버전).

장소는 places 테이블에서 읽는다. 데이터 적재는 pipeline/load_places.py.

TODO(F-05): 공휴일, 격주 휴관(closed_rule), 한파특보 운영시간 반영
"""
import math
import os
from datetime import datetime
from functools import cache
from zoneinfo import ZoneInfo

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

KST = ZoneInfo("Asia/Seoul")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WALK_M_PER_MIN = 67  # 분속 67m
DETOUR = 1.3  # 직선거리 → 걷는 거리 보정
CLOSING_SOON_MIN = 30

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://app:dev@localhost:5433/app")

PLACE_COLUMNS = """
    id, name, name_en, category, indoor, address, access, hours,
    hours_confidence, closed_rule, holiday_closed, cold_alert_hours, season,
    seat_type, amenities, capacity, source, raw_hours, notes, norm_method,
    ST_X(geom::geometry) AS lon, ST_Y(geom::geometry) AS lat
"""


@cache
def pool() -> ConnectionPool:
    """첫 요청 때 연결 풀을 만든다(임포트만으로는 DB에 붙지 않는다)."""
    return ConnectionPool(DATABASE_URL, min_size=1, max_size=5, kwargs={"row_factory": dict_row}, open=True)


def count_places() -> int:
    with pool().connection() as conn:
        return conn.execute("SELECT count(*) AS n FROM places").fetchone()["n"]


def get_place(place_id: str) -> dict | None:
    with pool().connection() as conn:
        return conn.execute(f"SELECT {PLACE_COLUMNS} FROM places WHERE id = %s", (place_id,)).fetchone()


def find_within(lat: float, lon: float, radius_m: float) -> list[dict]:
    """반경 radius_m 안의 장소와 직선거리(dist_m). 구면 계산이라 distance_m과 같은 기준이다."""
    sql = f"""
        WITH pt AS (SELECT ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography AS g)
        SELECT {PLACE_COLUMNS}, ST_Distance(geom, pt.g, false) AS dist_m
        FROM places, pt
        WHERE ST_DWithin(geom, pt.g, %(r)s, false)
        ORDER BY dist_m, id  -- 정렬 키가 같은 장소는 가까운 순으로 고정
    """
    with pool().connection() as conn:
        return conn.execute(sql, {"lat": lat, "lon": lon, "r": radius_m}).fetchall()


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


def nearby(lat, lon, walk_min=5, now=None, include_all=False) -> list[dict]:
    now = now or datetime.now(KST)
    max_dist = walk_min * WALK_M_PER_MIN / DETOUR
    cards = []
    for p in find_within(lat, lon, max_dist):
        status, closes_at = judge(p, now)
        if not include_all and status in ("closed", "check"):
            continue
        cards.append(to_card(p, p["dist_m"], status, closes_at))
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
