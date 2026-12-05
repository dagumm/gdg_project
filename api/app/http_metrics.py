"""HTTP 요청 메트릭(F-12). /metrics에서 Prometheus가 가져간다.

라벨에는 실제 주소(/v1/places/lib-58)가 아니라 라우트 모양(/v1/places/{place_id})을 써서
장소 수만큼 시계열이 늘어나지 않게 한다.
"""
import time

from prometheus_client import Counter, Histogram
from starlette.middleware.base import BaseHTTPMiddleware

REQUESTS = Counter("http_requests_total", "API 요청 수", ["method", "route", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds", "API 응답 시간", ["method", "route"],
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10),
)
SKIP = {"/metrics", "/healthz", "/readyz"}  # 수집·헬스체크 요청은 세지 않는다


def _route(request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or "unmatched"


class HttpMetrics(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        t0 = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = _route(request)
            if route not in SKIP:
                LATENCY.labels(request.method, route).observe(time.perf_counter() - t0)
                REQUESTS.labels(request.method, route, str(status)).inc()
