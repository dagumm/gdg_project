"""한파특보 발효 여부를 DB(weather_alerts 테이블)에서 읽어 메모리에 둔다(F-05).

데이터는 pipeline/fetch_alerts.py가 기상특보 API에서 받아 넣는다.
DB 조회가 실패하면 마지막으로 읽은 값을 쓰고, 그마저 없으면 '특보 없음'으로 판정한다.
"""
import logging
import time

log = logging.getLogger(__name__)
REFRESH_SEC = 10 * 60
KEY = "cold_wave_seoul"

_active = False
_loaded_at = 0.0


def cold_alert_active() -> bool:
    global _active, _loaded_at
    if _loaded_at and time.monotonic() - _loaded_at < REFRESH_SEC:
        return _active
    try:
        from .places import pool

        with pool().connection() as conn:
            row = conn.execute("SELECT active FROM weather_alerts WHERE key = %s", (KEY,)).fetchone()
        _active = bool(row and row["active"])
        _loaded_at = time.monotonic()
    except Exception as e:  # 테이블이 없거나 DB가 잠깐 안 될 때
        log.warning("한파특보 상태를 못 읽음, 마지막 값 사용: %s", e)
    return _active
