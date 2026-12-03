"""작업별 출력 스키마. 검증을 통과하지 못한 응답은 호출한 쪽에 넘기지 않는다."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Conditions(BaseModel):
    """F-03 조건 JSON. 모든 필드는 선택이다."""

    model_config = ConfigDict(extra="forbid")
    indoor: bool | None = None
    quiet: bool | None = None
    max_walk_min: int | None = Field(default=None, ge=1, le=20)
    needs: list[Literal["backrest", "heating"]] | None = None
    stay_minutes: int | None = Field(default=None, ge=0, le=600)
    language: Literal["ko", "en"] | None = None


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    reason: str = Field(max_length=120)


class Explanations(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reasons: list[Reason]


class NameItem(BaseModel):
    """F-08 장소명 번역 한 건."""

    model_config = ConfigDict(extra="forbid")
    ko: str
    en: str = Field(max_length=80)


class NameTranslations(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[NameItem]


def json_schema(model: type[BaseModel]) -> dict:
    """OpenAI 구조화 출력(strict)용 스키마: 모든 필드 required, 선택 필드는 null 허용."""

    def fix(node: dict) -> dict:
        if node.get("type") == "object" or "properties" in node:
            node["additionalProperties"] = False
            node["required"] = list(node.get("properties", {}))
            for p in node.get("properties", {}).values():
                fix(p)
        for key in ("items", "anyOf"):
            v = node.get(key)
            if isinstance(v, dict):
                fix(v)
            elif isinstance(v, list):
                for x in v:
                    fix(x)
        # 범위·길이 제한은 strict 모드에서 지원이 일정하지 않아 빼고 보낸다(검증은 pydantic이 한다)
        for k in ("default", "title", "minimum", "maximum", "minLength", "maxLength"):
            node.pop(k, None)
        for d in node.get("$defs", {}).values():
            fix(d)
        return node

    return fix(model.model_json_schema())
