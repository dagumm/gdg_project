"""LLM 응답 캐시. Redis가 있으면 Redis, 없으면 프로세스 메모리를 쓴다."""
import json
import logging
import os
import time

log = logging.getLogger(__name__)


class Cache:
    def __init__(self, url: str | None = None):
        self._mem: dict[str, tuple[float, str]] = {}
        self._redis = None
        url = url if url is not None else os.environ.get("REDIS_URL")
        if url:
            try:
                import redis

                self._redis = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
            except Exception as e:  # redis 패키지가 없거나 주소가 잘못됐을 때
                log.warning("Redis 사용 안 함: %s", e)

    def get(self, key: str):
        if self._redis is not None:
            try:
                v = self._redis.get(key)
                return json.loads(v) if v else None
            except Exception as e:
                log.warning("Redis 읽기 실패, 메모리 캐시 사용: %s", e)
        hit = self._mem.get(key)
        if hit and hit[0] > time.time():
            return json.loads(hit[1])
        return None

    def set(self, key: str, value, ttl: int) -> None:
        raw = json.dumps(value, ensure_ascii=False)
        if self._redis is not None:
            try:
                self._redis.set(key, raw, ex=ttl)
                return
            except Exception as e:
                log.warning("Redis 쓰기 실패, 메모리 캐시 사용: %s", e)
        self._mem[key] = (time.time() + ttl, raw)

    def incr(self, key: str, amount: int, ttl: int) -> int:
        """일일 토큰 예산 같은 카운터."""
        if self._redis is not None:
            try:
                n = self._redis.incrby(key, amount)
                self._redis.expire(key, ttl)
                return int(n)
            except Exception as e:
                log.warning("Redis 카운터 실패, 메모리 사용: %s", e)
        exp, raw = self._mem.get(key, (time.time() + ttl, "0"))
        n = int(json.loads(raw)) + amount
        self._mem[key] = (exp, json.dumps(n))
        return n
