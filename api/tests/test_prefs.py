"""선호 조건 필터(F-01) 단위 테스트. DB 없이 돈다."""
from datetime import datetime

import pytest

from app.judge import KST
from app.prefs import matches, matches_all
from app.sources import source_info

NOW = datetime(2026, 12, 2, 14, 0, tzinfo=KST)  # 수요일 14시
LIBRARY = {"category": "library", "indoor": True, "amenities": []}
OFFICE = {"category": "public_office", "indoor": True, "amenities": []}
BENCH = {"category": "bench", "indoor": False, "amenities": []}
BACKREST_BENCH = {"category": "bench", "indoor": False, "amenities": ["backrest"]}


def test_indoor():
    assert matches("indoor", LIBRARY, "open", "22:00", NOW)
    assert not matches("indoor", BENCH, "always", None, NOW)


def test_quiet_is_library_only():
    assert matches("quiet", LIBRARY, "open", "22:00", NOW)
    assert not matches("quiet", OFFICE, "open", "18:00", NOW)


def test_backrest():
    assert matches("backrest", OFFICE, "open", "18:00", NOW)
    assert matches("backrest", BACKREST_BENCH, "always", None, NOW)
    assert not matches("backrest", BENCH, "always", None, NOW)


def test_long_stay_needs_an_hour():
    assert matches("long_stay", LIBRARY, "open", "15:00", NOW)  # 60분 남음
    assert not matches("long_stay", LIBRARY, "open", "14:59", NOW)
    assert not matches("long_stay", LIBRARY, "closing_soon", "14:20", NOW)
    assert not matches("long_stay", OFFICE, "open", "18:00", NOW)


def test_all_prefs_must_match():
    assert matches_all(("indoor", "quiet"), LIBRARY, "open", "22:00", NOW)
    assert not matches_all(("indoor", "quiet"), OFFICE, "open", "18:00", NOW)
    assert matches_all((), BENCH, "always", None, NOW)


def test_unknown_pref():
    with pytest.raises(ValueError):
        matches("toilet", LIBRARY, "open", "22:00", NOW)


def test_source_info():
    info = source_info("seoul_library")
    assert info["collected_at"] == "2026-11-27" and info["license"] == "공공누리"
    assert source_info("unknown_src") == {"id": "unknown_src", "name": "unknown_src"}
    assert source_info(None) is None
