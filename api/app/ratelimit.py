"""IP별 호출 제한. 1분 단위 카운터를 Redis에 두어 api 파드가 여러 개여도 함께 센다.

Redis가 없거나 잠깐 안 되면 파드 메모리로 세고, 그것도 안 되면 막지 않고 통과시킨다
(제한 장치 때문에 서비스가 멈추지 않게).
한도는 환경변수로 바꾼다: RATE_RECOMMEND(기본 10), RATE_DEFAULT(기본 60), 0이면 제한 없음.
"""
import logging
import os
import time

from fastapi import HTTPException, Request

log = logging.getLogger(__name__)
WINDOW_SEC = 60
_redis = None
_redis_tried = False
_mem: dict[str, tuple[int, int]] = {}  # key -> (창 번호, 횟수)


def _get_redis():
    global _redis, _redis_tried
    if not _redis_tried:
        _redis_tried = True
        url = os.environ.get("REDIS_URL")
        if url:
            try:
                import redis

                _redis = redis.Redis.from_url(url, socket_timeout=0.3, socket_connect_timeout=0.3)
            except Exception as e:
                log.warning("호출 제한: Redis 사용 안 함: %s", e)
    return _redis


def client_ip(request: Request) -> str:
    """Traefik이 붙인 X-Forwarded-For의 마지막 값(프록시가 본 실제 접속자). 없으면 직접 접속 주소."""
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _count(key: str, window: int) -> int:
    r = _get_redis()
    if r is not None:
        try:
            full = f"rl:{key}:{window}"
            n = r.incr(full)
            if n == 1:
                r.expire(full, WINDOW_SEC * 2)
            return int(n)
        except Exception as e:
            log.warning("호출 제한: Redis 실패, 메모리로 셉니다: %s", e)
    w, n = _mem.get(key, (window, 0))
    n = n + 1 if w == window else 1
    _mem[key] = (window, n)
    if len(_mem) > 10000:  # 오래된 항목 정리
        for k in [k for k, (ww, _) in _mem.items() if ww != window]:
            _mem.pop(k, None)
    return n


def limit(name: str, env: str, default: int):
    """라우트에 Depends(limit("recommend", "RATE_RECOMMEND", 10))로 붙인다."""

    def dep(request: Request):
        max_calls = int(os.environ.get(env, default))
        if max_calls <= 0:
            return
        now = int(time.time())
        n = _count(f"{name}:{client_ip(request)}", now // WINDOW_SEC)
        if n > max_calls:
            retry = WINDOW_SEC - now % WINDOW_SEC
            raise HTTPException(429, "too many requests", headers={"Retry-After": str(retry)})

    return dep
