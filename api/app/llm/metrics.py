"""LLM 호출 메트릭(F-10). /metrics에서 Prometheus가 가져간다."""
from prometheus_client import Counter, Histogram

REQUESTS = Counter("llm_requests_total", "LLM 호출 수", ["task", "model", "outcome"])
LATENCY = Histogram("llm_latency_seconds", "LLM 응답 시간", ["task", "model"], buckets=(0.25, 0.5, 1, 2, 3, 5, 8))
TOKENS = Counter("llm_tokens_total", "LLM 토큰 수", ["task", "model", "kind"])
COST = Counter("llm_cost_usd_total", "LLM 추정 비용(USD)", ["task", "model"])
CACHE_HITS = Counter("llm_cache_hits_total", "LLM 캐시 적중 수", ["task"])
SCHEMA_FAILS = Counter("llm_schema_failures_total", "스키마 검증 실패 수", ["task", "model"])
FALLBACKS = Counter("llm_fallbacks_total", "폴백 수", ["task", "reason"])
