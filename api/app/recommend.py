"""AI 상황 추천(F-03).

LLM은 장소를 만들지 않는다. 입력을 조건 JSON으로 바꾸고(호출 1), 조회 결과를 설명만 한다(호출 2).
장소는 항상 DB 조회(search)로만 나온다. LLM이 실패하면 가장 가까운 상황 버튼 조건으로 같은 조회를 하고
설명 없이 결과만 돌려준다.
"""
from datetime import datetime

from .judge import _to_min
from .llm import LLMUnavailable
from .llm.schemas import Conditions

BUTTONS = {
    "quick_sit": Conditions(max_walk_min=3),
    "study": Conditions(indoor=True, quiet=True, stay_minutes=60),
    "warm_up": Conditions(indoor=True, needs=["heating"]),
}
WARM_FIRST = {"climate_shelter", "public_office", "welfare"}  # 한파쉼터·기후동행쉼터
DEFAULT_WALK = 5
# 겨울(11~3월)에는 실내 장소가 멀리 있어 도보 15분. 홈 화면(주변 장소)과 같은 기준
WINTER_WALK = 15
WINTER_MONTHS = {11, 12, 1, 2, 3}
TOP_N = 3

_KEYWORDS = {
    "study": ("공부", "조용", "책", "과제", "study", "quiet", "read", "work", "homework"),
    "warm_up": ("추워", "추운", "춥", "따뜻", "몸 녹", "cold", "warm", "freezing", "heat"),
}


def guess_button(text: str) -> str:
    t = text.lower()
    for name, words in _KEYWORDS.items():
        if any(w in t for w in words):
            return name
    return "quick_sit"


def _fits(card: dict, cond: Conditions, now: datetime) -> bool:
    if card.get("access") == "check":  # 이용 대상이 불확실한 곳(작은도서관 등)은 추천하지 않는다
        return False
    if cond.indoor and not card["indoor"]:
        return False
    if cond.quiet and card["category"] != "library":
        return False
    needs = cond.needs or []
    if "heating" in needs and not card["indoor"]:
        return False
    if "backrest" in needs and not (card["indoor"] or "backrest" in card.get("amenities", [])):
        return False
    if cond.stay_minutes and card["closes_at"]:
        if _to_min(card["closes_at"]) - (now.hour * 60 + now.minute) < cond.stay_minutes:
            return False
    return True


def _explain_input(cards: list[dict], cond: Conditions, lang: str) -> dict:
    keep = ("id", "name", "category", "indoor", "walk_min", "status", "closes_at")
    wants = cond.model_dump(exclude_none=True, exclude={"needs", "language"})  # 요구 사항을 장소 특징처럼 쓰지 않게
    places = []
    for c in cards:
        item = {k: c[k] for k in keep}
        if lang == "en" and c.get("name_en"):
            item["name"] = c["name_en"]  # 영어 이유 문장에 한글 이름이 섞이지 않게
        places.append(item)
    return {"lang": lang, "wants": wants, "places": places}


# 장소 데이터에 없는 특징. 이유에 나오면 LLM 문장 대신 규칙 문장을 쓴다
UNSUPPORTED = ("난방", "따뜻", "와이파이", "콘센트", "충전", "화장실", "카페", "음료", "커피",
               "heat", "warm", "wifi", "wi-fi", "outlet", "charg", "toilet", "restroom", "cafe", "coffee", "drink")


def rule_reason(card: dict, lang: str) -> str:
    """데이터 필드만으로 만드는 이유 문장."""
    until = card["closes_at"]
    if lang == "en":
        where = "Indoor" if card["indoor"] else "Outdoor"
        when = f"open until {until}" if until else ("always open" if card["status"] == "always" else "open now")
        return f"{where}, {card['walk_min']} min walk, {when}"
    where = "실내" if card["indoor"] else "야외"
    when = f"{until}까지 열려요" if until else ("항상 이용 가능" if card["status"] == "always" else "지금 열려 있어요")
    return f"도보 {card['walk_min']}분, {where} · {when}"


def safe_reason(reason: str, card: dict, lang: str) -> str:
    low = reason.lower()
    return rule_reason(card, lang) if any(w in low for w in UNSUPPORTED) else reason


def recommend(*, lat, lon, now: datetime, search, gateway, lang="ko", situation=None, text=None, prefs=()) -> dict:
    fallback = False
    if situation:
        cond = BUTTONS[situation]
    else:
        try:
            cond = gateway.run("conditions", {"text": text, "prefs": list(prefs)})
        except LLMUnavailable:
            cond, fallback = BUTTONS[guess_button(text)], True

    default_walk = WINTER_WALK if now.month in WINTER_MONTHS else DEFAULT_WALK
    walk = cond.max_walk_min or default_walk  # 사용자가 시간을 말했거나 '빠르게 앉기'(3분)면 그대로
    cards = [c for c in search(lat, lon, walk, now, False, tuple(prefs)) if _fits(c, cond, now)]
    if "heating" in (cond.needs or []):
        cards.sort(key=lambda c: c["category"] not in WARM_FIRST)  # 정렬은 안정적이라 기존 순서 유지
    top = cards[:TOP_N]

    result = {"conditions": cond.model_dump(exclude_none=True), "fallback": fallback, "places": top, "alternative": None}
    if not top:
        result["alternative"] = {"walk_min": min(walk * 2, 20)}  # 조건 하나 풀기: 도보 시간 두 배
        return result
    if fallback:
        return result

    try:
        exp = gateway.run("explain", _explain_input(top, cond, lang))
        reasons = {r.id: r.reason for r in exp.reasons}
        if set(reasons) != {c["id"] for c in top}:  # 없는 장소 id를 지어내거나 빠뜨리면 설명을 버린다
            raise LLMUnavailable("설명 id 불일치")
        for c in top:
            c["reason"] = safe_reason(reasons[c["id"]], c, lang)
    except LLMUnavailable:
        result["fallback"] = True
    return result
