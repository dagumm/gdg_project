"""F-05 판정 단위 테스트. DB·외부 API 없이 돈다.

2026-12 달력: 1일 화, 2일 수, 5일 토, 6일 일, 7일 월(첫째), 9일 수(둘째), 14일 월(둘째), 25일 금(성탄절)
"""
from datetime import date, datetime

from app.judge import KST, closed_by_rule, judge, night_check, parse_closed_rule

HOLIDAYS = frozenset({date(2026, 12, 25)})

LIBRARY = {  # 평일 09~22, 주말 09~18, 공휴일 휴관, 매월 1·3주 월요일 휴관
    "indoor": True,
    "hours_confidence": "data",
    "holiday_closed": True,
    "closed_rule": "매월 1·3주 월요일",
    "hours": {d: [["09:00", "22:00"]] for d in ["mon", "tue", "wed", "thu", "fri"]}
    | {"sat": [["09:00", "18:00"]], "sun": [["09:00", "18:00"]]},
}
OFFICE = {  # 주민센터: 평일 09~18, 주말 휴무
    "indoor": True,
    "hours_confidence": "type_default",
    "holiday_closed": True,
    "closed_rule": "",
    "hours": {d: [["09:00", "18:00"]] for d in ["mon", "tue", "wed", "thu", "fri"]} | {"sat": [], "sun": []},
}
BENCH = {"indoor": False, "hours_confidence": "always", "hours": {}}


def at(day, h, m=0):
    return datetime(2026, 12, day, h, m, tzinfo=KST)


def test_weekday_14():
    assert judge(LIBRARY, at(2, 14), HOLIDAYS) == ("open", "22:00")
    assert judge(OFFICE, at(2, 14), HOLIDAYS) == ("open", "18:00")


def test_weekday_19():
    assert judge(LIBRARY, at(2, 19), HOLIDAYS) == ("open", "22:00")
    assert judge(OFFICE, at(2, 19), HOLIDAYS) == ("closed", None)


def test_closing_soon():
    assert judge(LIBRARY, at(2, 21, 40), HOLIDAYS) == ("closing_soon", "22:00")


def test_saturday_14():
    assert judge(LIBRARY, at(5, 14), HOLIDAYS) == ("open", "18:00")
    assert judge(OFFICE, at(5, 14), HOLIDAYS) == ("closed", None)


def test_sunday_14():
    assert judge(LIBRARY, at(6, 14), HOLIDAYS) == ("open", "18:00")
    assert judge(OFFICE, at(6, 14), HOLIDAYS) == ("closed", None)


def test_holiday():
    assert judge(LIBRARY, at(25, 14), HOLIDAYS) == ("closed", None)
    assert judge(LIBRARY | {"holiday_closed": False}, at(25, 14), HOLIDAYS) == ("open", "22:00")
    assert judge(LIBRARY | {"holiday_closed": None}, at(25, 14), HOLIDAYS) == ("open", "22:00")
    assert judge(BENCH, at(25, 14), HOLIDAYS) == ("always", None)
    # 공휴일 목록을 못 받았으면 평상시로 판정
    assert judge(LIBRARY, at(25, 14)) == ("open", "22:00")


def test_first_monday():
    assert judge(LIBRARY, at(7, 14), HOLIDAYS) == ("closed", None)  # 첫째 월요일 휴관
    assert judge(LIBRARY, at(14, 14), HOLIDAYS) == ("open", "22:00")  # 둘째 월요일은 운영
    assert judge(LIBRARY, at(21, 14), HOLIDAYS) == ("closed", None)  # 셋째 월요일 휴관


def test_rules_in_current_data():
    # 지금 데이터에 있는 closed_rule 두 가지
    assert parse_closed_rule("매월 2,4주 수요일") == [(frozenset({2, 4}), 2)]
    assert parse_closed_rule("매월 2·4주 월요일") == [(frozenset({2, 4}), 0)]
    assert closed_by_rule("매월 2,4주 수요일", date(2026, 12, 9))  # 둘째 수
    assert not closed_by_rule("매월 2,4주 수요일", date(2026, 12, 2))  # 첫째 수
    assert closed_by_rule("매월 2·4주 월요일", date(2026, 12, 28))  # 넷째 월


def test_rule_variants():
    assert parse_closed_rule("매월 첫째·셋째 월요일") == [(frozenset({1, 3}), 0)]
    assert closed_by_rule("매월 마지막주 화요일", date(2026, 12, 29))
    assert not closed_by_rule("매월 마지막주 화요일", date(2026, 12, 22))
    assert closed_by_rule("매주 금요일", date(2026, 12, 4))
    assert parse_closed_rule("") == [] and parse_closed_rule(None) == []


def test_unknown_and_weekend_unverified():
    assert judge({"hours_confidence": "unknown"}, at(2, 14), HOLIDAYS) == ("check", None)
    shop = {"hours_confidence": "weekend_unverified", "hours": {"sat": [["09:00", "18:00"]], "wed": [["09:00", "18:00"]]}}
    assert judge(shop, at(5, 14), HOLIDAYS) == ("check", None)
    assert judge(shop, at(2, 14), HOLIDAYS) == ("open", "18:00")


def test_night_check():
    assert night_check(BENCH, at(2, 23))
    assert night_check(BENCH, at(2, 5, 59))
    assert not night_check(BENCH, at(2, 6))
    assert not night_check(BENCH, at(2, 14))
    assert not night_check(LIBRARY, at(2, 23))


# ── 한파특보 ──
ALL_DAY = {d: [["00:00", "24:00"]] for d in ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}
GU_OFFICE = OFFICE | {"cold_alert_hours": ALL_DAY}  # 구청 응급대피소: 특보 때 24시간


def test_cold_alert_switches_to_alert_hours():
    assert judge(GU_OFFICE, at(2, 23), HOLIDAYS) == ("closed", None)  # 평소 밤 11시는 닫힘
    assert judge(GU_OFFICE, at(2, 23), HOLIDAYS, cold_alert=True) == ("open", None)  # 특보 중 24시간
    assert judge(GU_OFFICE, at(6, 3), HOLIDAYS, cold_alert=True) == ("open", None)  # 일요일 새벽도
    assert judge(GU_OFFICE, at(25, 14), HOLIDAYS, cold_alert=True) == ("open", None)  # 공휴일도


def test_cold_alert_without_alert_hours_is_normal():
    assert judge(LIBRARY, at(2, 23), HOLIDAYS, cold_alert=True) == ("closed", None)
    assert judge(LIBRARY, at(2, 14), HOLIDAYS, cold_alert=True) == ("open", "22:00")


def test_24h_does_not_say_closing_soon():
    place = {"hours_confidence": "data", "hours": ALL_DAY}
    assert judge(place, at(2, 23, 50), HOLIDAYS) == ("open", None)
