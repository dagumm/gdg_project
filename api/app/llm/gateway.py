"""LLM 게이트웨이(F-10).

- 모델 추상화: 작업별 모델은 환경변수로 고른다. 1순위가 실패하면 2순위 모델로 넘어간다.
- 출력 검증: 작업별 pydantic 스키마를 통과한 응답만 돌려준다.
- 캐시: 같은 입력은 다시 부르지 않는다(조건 변환 7일, 설명 10분).
- 비용 한도: 하루 토큰 예산을 넘으면 호출하지 않는다(호출한 쪽이 규칙 기반으로 폴백).
- 메트릭: 호출 수·지연·토큰·추정 비용·캐시 적중·스키마 실패·폴백.

환경변수
  OPENAI_API_KEY, LLM_MODEL(기본 gpt-4.1-mini)
  LLM_FALLBACK_BASE_URL, LLM_FALLBACK_MODEL  예: http://ollama:11434/v1, qwen2.5:3b
  LLM_DAILY_TOKEN_BUDGET(기본 200000), LLM_TIMEOUT_SEC(기본 5)
  LLM_PRICE_IN_PER_M, LLM_PRICE_OUT_PER_M  100만 토큰당 USD(추정 비용용)
"""
import hashlib
import json
import logging
import os
import time
from datetime import date
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ValidationError

from . import metrics as M
from .cache import Cache
from .providers import OpenAICompatible, Provider
from .schemas import Conditions, Explanations, NameTranslations, json_schema

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"
TASKS = {
    "conditions": {"prompt": "conditions_v1", "schema": Conditions, "ttl": 7 * 24 * 3600},
    "explain": {"prompt": "explain_v2", "schema": Explanations, "ttl": 10 * 60},
    "translate_names": {"prompt": "translate_names_v1", "schema": NameTranslations, "ttl": 30 * 24 * 3600,
                        "max_tokens": 3000},
}


def _brief(e: Exception) -> str:
    """로그용 짧은 오류 설명. 키 같은 비밀값이 담길 수 있는 요청 내용은 넣지 않는다."""
    status = getattr(getattr(e, "response", None), "status_code", None)
    return f"{type(e).__name__}" + (f" HTTP {status}" if status else "") + f": {str(e)[:150]}"


class LLMUnavailable(Exception):
    """모든 모델이 실패했거나 예산을 넘었다. 호출한 쪽은 규칙 기반 결과를 쓴다."""


class Gateway:
    def __init__(self, providers: list[Provider], cache_: Cache | None = None, daily_token_budget: int = 200_000,
                 timeout: float = 5.0, price_in: float = 0.4, price_out: float = 1.6):
        self.providers = providers
        self.cache = cache_ or Cache(url="")
        self.budget, self.timeout = daily_token_budget, timeout
        self.price_in, self.price_out = price_in, price_out

    def run(self, task: str, payload) -> BaseModel:
        cfg = TASKS[task]
        model_cls: type[BaseModel] = cfg["schema"]
        user = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, sort_keys=True)
        key = f"llm:{task}:{cfg['prompt']}:" + hashlib.sha1(user.encode()).hexdigest()

        cached = self.cache.get(key)
        if cached is not None:
            M.CACHE_HITS.labels(task).inc()
            return model_cls.model_validate(cached)

        if not self.providers:
            M.FALLBACKS.labels(task, "no_model").inc()
            raise LLMUnavailable("설정된 모델이 없음")
        budget_key = f"llm:tokens:{date.today().isoformat()}"
        if (self.cache.get(budget_key) or 0) >= self.budget:
            M.FALLBACKS.labels(task, "budget").inc()
            raise LLMUnavailable("일일 토큰 예산 초과")

        system = (PROMPTS / f"{cfg['prompt']}.md").read_text(encoding="utf-8")
        schema = json_schema(model_cls)
        for p in self.providers:
            t0 = time.perf_counter()
            try:
                out = p.complete(system, user, task, schema, self.timeout, cfg.get("max_tokens", 400))
            except Exception as e:
                log.warning("LLM 호출 실패 task=%s model=%s: %s", task, p.model, _brief(e))
                M.REQUESTS.labels(task, p.model, "error").inc()
                continue
            finally:
                M.LATENCY.labels(task, p.model).observe(time.perf_counter() - t0)
            M.TOKENS.labels(task, p.model, "in").inc(out.tokens_in)
            M.TOKENS.labels(task, p.model, "out").inc(out.tokens_out)
            M.COST.labels(task, p.model).inc((out.tokens_in * self.price_in + out.tokens_out * self.price_out) / 1e6)
            self.cache.incr(budget_key, out.tokens_in + out.tokens_out, ttl=2 * 24 * 3600)
            try:
                result = model_cls.model_validate(json.loads(out.text))
            except (ValueError, ValidationError) as e:
                log.warning("LLM 응답 검증 실패 task=%s model=%s tokens_out=%s: %s", task, p.model, out.tokens_out, _brief(e))
                M.SCHEMA_FAILS.labels(task, p.model).inc()
                M.REQUESTS.labels(task, p.model, "invalid").inc()
                continue
            M.REQUESTS.labels(task, p.model, "ok").inc()
            self.cache.set(key, result.model_dump(), cfg["ttl"])
            return result

        M.FALLBACKS.labels(task, "all_failed").inc()
        raise LLMUnavailable("모든 모델 실패")


@cache
def get_gateway() -> Gateway:
    env = os.environ.get
    providers: list[Provider] = []
    if env("OPENAI_API_KEY"):
        providers.append(OpenAICompatible(env("LLM_MODEL", "gpt-4.1-mini"), env("OPENAI_API_KEY")))
    if env("LLM_FALLBACK_BASE_URL") and env("LLM_FALLBACK_MODEL"):
        providers.append(OpenAICompatible(env("LLM_FALLBACK_MODEL"), env("LLM_FALLBACK_API_KEY"), env("LLM_FALLBACK_BASE_URL"), name="self-hosted"))
    return Gateway(
        providers,
        Cache(),
        daily_token_budget=int(env("LLM_DAILY_TOKEN_BUDGET", "200000")),
        timeout=float(env("LLM_TIMEOUT_SEC", "5")),
        price_in=float(env("LLM_PRICE_IN_PER_M", "0.4")),
        price_out=float(env("LLM_PRICE_OUT_PER_M", "1.6")),
    )
