"""온보딩 선호 조건(F-01) 필터. 장소 유형으로 판단한다(편의 요소 데이터가 거의 없어서).

- indoor     실내만             : 실내 장소
- quiet      조용한 곳          : 도서관
- backrest   등받이 있는 좌석   : 실내 전체 + 등받이 정보가 있는 야외 좌석
- long_stay  오래 머물 수 있음  : 도서관이고 지금 열려 있으며 닫기까지 1시간 이상
"""
from datetime import datetime

from .judge import _to_min

PREFS = ("indoor", "quiet", "backrest", "long_stay")
LONG_STAY_MIN = 60


def matches(pref: str, place: dict, status: str, closes_at: str | None, now: datetime) -> bool:
    if pref == "indoor":
        return bool(place.get("indoor"))
    if pref == "quiet":
        return place.get("category") == "library"
    if pref == "backrest":
        return bool(place.get("indoor")) or "backrest" in (place.get("amenities") or [])
    if pref == "long_stay":
        if place.get("category") != "library" or status != "open" or not closes_at:
            return False
        return _to_min(closes_at) - (now.hour * 60 + now.minute) >= LONG_STAY_MIN
    raise ValueError(f"알 수 없는 선호 조건: {pref}")


def matches_all(prefs, place, status, closes_at, now) -> bool:
    return all(matches(p, place, status, closes_at, now) for p in prefs)
