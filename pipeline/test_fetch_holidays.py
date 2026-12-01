from datetime import date

import pytest

from fetch_holidays import parse_items


def body(items, code="00"):
    return {"response": {"header": {"resultCode": code}, "body": {"items": items}}}


def test_many_items():
    rows = parse_items(body({"item": [
        {"locdate": 20261003, "dateName": "개천절", "isHoliday": "Y"},
        {"locdate": 20261005, "dateName": "대체공휴일", "isHoliday": "Y"},
    ]}))
    assert rows == [(date(2026, 10, 3), "개천절"), (date(2026, 10, 5), "대체공휴일")]


def test_single_item_is_dict():
    assert parse_items(body({"item": {"locdate": 20261225, "dateName": "기독탄신일", "isHoliday": "Y"}})) == [
        (date(2026, 12, 25), "기독탄신일")
    ]


def test_empty_month():
    assert parse_items(body("")) == []


def test_not_holiday_skipped():
    assert parse_items(body({"item": {"locdate": 20260505, "dateName": "x", "isHoliday": "N"}})) == []


def test_api_error_raises():
    with pytest.raises(RuntimeError):
        parse_items(body("", code="30"))
