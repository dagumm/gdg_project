"""F-08 영어 장소명. LLM 대신 Fake 모델로 돌린다."""
import translate_names as T
from app.llm.gateway import Gateway, LLMUnavailable
from app.llm.providers import Fake


def fc(*names):
    return {"features": [{"properties": {"name": n}} for n in names]}


def test_generic_names_need_no_llm():
    data = fc("벤치", "피크닉 테이블", "정자")
    assert T.todo_names(data, {}) == []
    assert T.apply(data, {}) == 3
    assert [f["properties"]["name_en"] for f in data["features"]] == ["Bench", "Picnic table", "Gazebo"]


def test_skips_names_already_in_mapping():
    assert T.todo_names(fc("벤치", "꿈틀도서관", "휘경2동주민센터"), {"꿈틀도서관": "Kkumteul Library"}) == ["휘경2동주민센터"]


def test_translate_keeps_only_valid_answers():
    gw = Gateway([Fake([{"items": [
        {"ko": "꿈틀도서관", "en": "Kkumteul Library"},
        {"ko": "휘경2동주민센터", "en": "휘경 Community Center"},   # 한글 섞임 → 버림
        {"ko": "없던이름", "en": "Invented Place"},                  # 입력에 없던 이름 → 버림
    ]}])])
    out = T.translate(["꿈틀도서관", "휘경2동주민센터"], gw, LLMUnavailable)
    assert out == {"꿈틀도서관": "Kkumteul Library"}


def test_llm_failure_stops_without_crash():
    gw = Gateway([Fake([RuntimeError("down")])])
    assert T.translate(["꿈틀도서관"], gw, LLMUnavailable) == {}


def test_missing_translation_stays_none():
    data = fc("꿈틀도서관")
    assert T.apply(data, {}) == 0
    assert data["features"][0]["properties"]["name_en"] is None
