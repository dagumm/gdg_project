"""이용 가능 판정(F-05). DB·외부 API 없이 동작하는 순수 함수만 둔다.

판정 순서
1. 항상 열린 야외 좌석 → always
2. 한파특보 발효 중이고 특보 운영시간(cold_alert_hours)이 있으면 → 그 시간으로 판정(공휴일·휴관 무시)
3. 운영시간 모름 → check
4. 공휴일이고 holiday_closed가 참 → closed
5. 격주 휴관 규칙(closed_rule)에 걸림 → closed
6. 주말 운영 미확인 장소의 주말 → check
7. 오늘 운영 구간 안 → open(30분 이하 남으면 closing_soon), 밖 → closed
"""
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
KO_DAYS = "월화수목금토일"
CLOSING_SOON_MIN = 30
NIGHT_START, NIGHT_END = 22, 6  # 야외 장소 '야간 조명 확인 필요' 구간

# "매월 2·4주 월요일", "매월 2,4주 수요일", "매월 첫째·셋째 월요일", "매월 마지막주 화요일", "매주 금요일"
_ORDINALS = {"첫": 1, "둘": 2, "셋": 3, "넷": 4, "다섯": 5, "마지막": -1}
_MONTHLY = re.compile(r"매월\s*([0-9첫둘셋넷다섯마지막째번,·\s및]+?)\s*(?:번째|째)?\s*주?\s*([월화수목금토일])요일")
_WEEKLY = re.compile(r"매주\s*([월화수목금토일])요일")


def _to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def parse_closed_rule(text: str | None) -> list[tuple[frozenset[int] | None, int]]:
    """휴관 규칙 문장을 (주차 집합, 요일 번호) 목록으로 바꾼다.

    주차 집합이 None이면 매주, -1은 마지막 주. 요일은 월=0 … 일=6.
    """
    if not text:
        return []
    rules = []
    for m in _MONTHLY.finditer(text):
        weeks = set()
        for tok in re.split(r"[,·\s및]+", m.group(1)):
            tok = tok.strip()
            if not tok:
                continue
            if tok.isdigit():
                weeks.add(int(tok))
            else:
                for word, n in _ORDINALS.items():
                    if tok.startswith(word):
                        weeks.add(n)
                        break
        if weeks:
            rules.append((frozenset(weeks), KO_DAYS.index(m.group(2))))
    for m in _WEEKLY.finditer(text):
        rules.append((None, KO_DAYS.index(m.group(1))))
    return rules


def week_of_month(d: date) -> int:
    """그 달에서 같은 요일 중 몇 번째인지(1~5)."""
    return (d.day - 1) // 7 + 1


def is_last_week(d: date) -> bool:
    return (d + timedelta(days=7)).month != d.month


def closed_by_rule(text: str | None, d: date) -> bool:
    for weeks, weekday in parse_closed_rule(text):
        if d.weekday() != weekday:
            continue
        if weeks is None or week_of_month(d) in weeks or (-1 in weeks and is_last_week(d)):
            return True
    return False


def _runs_past_midnight(hours: dict, now: datetime) -> bool:
    """오늘 24:00까지 열고 내일 00:00부터 다시 열면 자정에 닫히는 게 아니다(24시간 운영)."""
    tomorrow = DAYS[(now.weekday() + 1) % 7]
    return any(start == "00:00" for start, _ in hours.get(tomorrow, []))


def _in_hours(hours: dict | None, now: datetime) -> tuple[str, str | None]:
    hours = hours or {}
    cur = now.hour * 60 + now.minute
    for start, end in hours.get(DAYS[now.weekday()], []):
        s, e = _to_min(start), _to_min(end)
        if s <= cur < e:
            if end == "24:00" and _runs_past_midnight(hours, now):
                return "open", None
            if e - cur <= CLOSING_SOON_MIN:
                return "closing_soon", end
            return "open", end
    return "closed", None


def judge(place: dict, now: datetime, holidays=frozenset(), cold_alert: bool = False) -> tuple[str, str | None]:
    """이용 상태와 닫는 시각을 돌려준다. 상태: always / open / closing_soon / closed / check"""
    conf = place.get("hours_confidence")
    if conf == "always":
        return "always", None
    if cold_alert and place.get("cold_alert_hours"):
        return _in_hours(place["cold_alert_hours"], now)
    if conf == "unknown":
        return "check", None

    today = now.date()
    if today in holidays and place.get("holiday_closed") is True:
        return "closed", None
    if closed_by_rule(place.get("closed_rule"), today):
        return "closed", None

    day = DAYS[now.weekday()]
    if conf == "weekend_unverified" and day in ("sat", "sun"):
        return "check", None

    return _in_hours(place.get("hours"), now)


def night_check(place: dict, now: datetime) -> bool:
    """야외 장소를 밤 10시~아침 6시에 안내할 때 '야간 조명 확인 필요'를 붙인다."""
    return not place.get("indoor") and (now.hour >= NIGHT_START or now.hour < NIGHT_END)
