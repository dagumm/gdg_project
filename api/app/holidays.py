"""공휴일 목록을 DB(holidays 테이블)에서 읽어 메모리에 둔다.

데이터는 pipeline/fetch_holidays.py가 특일 정보 API에서 받아 넣는다.
DB 조회가 실패하면 마지막으로 읽은 목록을 그대로 쓰고, 그마저 없으면 평상시로 판정한다.
"""
import logging
import time
from datetime import date

log = logging.getLogger(__name__)
REFRESH_SEC = 6 * 60 * 60

_cache: frozenset[date] = frozenset()
_loaded_at = 0.0


def get_holidays() -> frozenset[date]:
    global _cache, _loaded_at
    if time.monotonic() - _loaded_at < REFRESH_SEC and _loaded_at:
        return _cache
    try:
        from .places import pool

        with pool().connection() as conn:
            rows = conn.execute("SELECT date FROM holidays").fetchall()
        _cache = frozenset(r["date"] for r in rows)
        _loaded_at = time.monotonic()
    except Exception as e:  # 테이블이 없거나 DB가 잠깐 안 될 때
        log.warning("공휴일 목록을 못 읽음, 마지막 값 사용: %s", e)
    return _cache
