"""모델 공급자. 같은 인터페이스로 외부 API와 자체 모델(OpenAI 호환 서버, 예: Ollama)을 부른다."""
import json
from dataclasses import dataclass

import httpx


@dataclass
class Completion:
    text: str
    tokens_in: int
    tokens_out: int


class Provider:
    name = "base"
    model = ""

    def complete(self, system: str, user: str, schema_name: str, schema: dict, timeout: float,
                 max_tokens: int = 400) -> Completion:
        raise NotImplementedError


class OpenAICompatible(Provider):
    """OpenAI Chat Completions 형식. base_url만 바꾸면 Ollama·vLLM 같은 자체 서빙 모델도 같은 코드로 부른다."""

    def __init__(self, model: str, api_key: str | None, base_url: str = "https://api.openai.com/v1", name: str = "openai"):
        self.model, self.api_key, self.base_url, self.name = model, api_key, base_url.rstrip("/"), name

    def complete(self, system, user, schema_name, schema, timeout, max_tokens=400):
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": schema_name, "schema": schema, "strict": True}},
            "max_completion_tokens": max_tokens,
        }
        r = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=timeout)
        r.raise_for_status()
        data = r.json()
        usage = data.get("usage") or {}
        return Completion(
            text=data["choices"][0]["message"]["content"] or "",
            tokens_in=int(usage.get("prompt_tokens", 0)),
            tokens_out=int(usage.get("completion_tokens", 0)),
        )


class Fake(Provider):
    """테스트용. 미리 정한 응답을 돌려주거나 예외를 낸다."""

    def __init__(self, outputs: list, name: str = "fake"):
        self.outputs, self.name, self.model, self.calls = list(outputs), name, name, 0

    def complete(self, system, user, schema_name, schema, timeout, max_tokens=400):
        self.calls += 1
        out = self.outputs.pop(0) if self.outputs else Exception("no output")
        if isinstance(out, Exception):
            raise out
        return Completion(text=out if isinstance(out, str) else json.dumps(out, ensure_ascii=False), tokens_in=50, tokens_out=20)
