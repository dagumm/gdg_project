"""F-03 AI 추천, F-10 게이트웨이 단위 테스트. DB·실제 LLM 없이 돈다."""
from datetime import datetime

import pytest

from app.judge import KST
from app.llm import Gateway, LLMUnavailable
from app.llm.cache import Cache
from app.llm.providers import Fake
from app.recommend import guess_button, recommend

NOW = datetime(2026, 12, 2, 14, 0, tzinfo=KST)
CARDS = [
    {"id": "bench-1", "name": "벤치", "category": "bench", "indoor": False, "walk_min": 1, "status": "always", "closes_at": None, "amenities": []},
    {"id": "lib-1", "name": "OO도서관", "category": "library", "indoor": True, "walk_min": 2, "status": "open", "closes_at": "22:00", "amenities": []},
    {"id": "lib-2", "name": "작은도서관", "category": "library", "indoor": True, "walk_min": 3, "status": "open", "closes_at": "14:40", "amenities": []},
    {"id": "clim-1", "name": "KT매장", "category": "climate_shelter", "indoor": True, "walk_min": 4, "status": "open", "closes_at": "20:00", "amenities": []},
]


def search(lat, lon, walk, now, include_all, prefs):
    search.walk = walk
    return [dict(c) for c in CARDS if c["walk_min"] <= walk]


def gw(*outputs):
    return Gateway([Fake(list(outputs))], Cache(url=""))


def reasons_for(*ids):
    return {"reasons": [{"id": i, "reason": f"{i} 이유"} for i in ids]}


def run(gateway, **kw):
    return recommend(lat=37.5, lon=127.0, now=NOW, search=search, gateway=gateway, **kw)


def test_button_skips_llm_for_conditions():
    g = gw(reasons_for("lib-1"))
    r = run(g, situation="study")
    assert [p["id"] for p in r["places"]] == ["lib-1"]  # lib-2는 60분 못 있음, 벤치·KT는 조용한 곳 아님
    assert r["places"][0]["reason"] == "lib-1 이유" and r["fallback"] is False
    assert g.providers[0].calls == 1  # 설명 호출 1번만


def test_text_uses_llm_conditions_and_ids_come_from_db():
    cond = {"indoor": True, "quiet": None, "max_walk_min": 5, "needs": None, "stay_minutes": None, "language": "en"}
    r = run(gw(cond, reasons_for("lib-1", "lib-2", "clim-1")), text="I need to get inside")
    assert {p["id"] for p in r["places"]} <= {c["id"] for c in CARDS}
    assert [p["id"] for p in r["places"]] == ["lib-1", "lib-2", "clim-1"]


def test_llm_down_falls_back_to_nearest_button():
    r = run(Gateway([], Cache(url="")), text="추워서 잠깐 들어갈 데")
    assert r["fallback"] is True and r["conditions"] == {"indoor": True, "needs": ["heating"]}
    assert r["places"][0]["id"] == "clim-1"  # 몸 녹이기는 쉼터 우선
    assert "reason" not in r["places"][0]


def test_invalid_llm_output_is_rejected():
    r = run(gw('{"indoor": "yes please"}', "not json"), text="quiet place to study")
    assert r["fallback"] is True and r["conditions"]["quiet"] is True


def test_made_up_place_in_reasons_is_dropped():
    r = run(gw(reasons_for("lib-1", "fake-999")), situation="study")
    assert r["fallback"] is True and "reason" not in r["places"][0]


def test_no_results_suggests_wider_walk():
    r = run(gw(), situation="quick_sit", prefs=())
    assert search.walk == 3
    empty = recommend(lat=0, lon=0, now=NOW, search=lambda *a: [], gateway=gw(), situation="warm_up")
    assert empty["places"] == [] and empty["alternative"] == {"walk_min": 20}  # 겨울 15분의 두 배, 최대 20분


def test_winter_uses_15_min_walk_for_study_and_warm_up():
    for situation in ("study", "warm_up"):
        run(gw(reasons_for("lib-1")), situation=situation)
        assert search.walk == 15  # NOW는 12월
    run(gw(reasons_for("bench-1")), situation="quick_sit")
    assert search.walk == 3  # 빠르게 앉기는 계절과 상관없이 3분


def test_summer_keeps_5_min_walk():
    summer = datetime(2026, 7, 1, 14, 0, tzinfo=KST)
    recommend(lat=37.5, lon=127.0, now=summer, search=search, gateway=gw(reasons_for("lib-1")), situation="study")
    assert search.walk == 5


def test_walk_from_text_is_kept_in_winter():
    cond = {"indoor": True, "quiet": None, "max_walk_min": 5, "needs": None, "stay_minutes": None, "language": "ko"}
    run(gw(cond, reasons_for("lib-1", "lib-2", "clim-1")), text="5분 안에 들어갈 데")
    assert search.walk == 5


def test_cache_avoids_second_call():
    fake = Fake([reasons_for("lib-1")])
    g = Gateway([fake], Cache(url=""))
    run(g, situation="study")
    run(g, situation="study")
    assert fake.calls == 1


def test_fallback_model_used_when_first_fails():
    first, second = Fake([TimeoutError()]), Fake([reasons_for("lib-1")])
    r = run(Gateway([first, second], Cache(url="")), situation="study")
    assert r["places"][0]["reason"] == "lib-1 이유" and second.calls == 1


def test_budget_exceeded():
    c = Cache(url="")
    g = Gateway([Fake([reasons_for("lib-1")] * 3)], c, daily_token_budget=10)
    run(g, situation="study")  # 70토큰 써서 예산 초과
    with pytest.raises(LLMUnavailable):
        g.run("explain", {"x": 1})


@pytest.mark.parametrize("text,button", [("공부할 곳", "study"), ("I'm freezing", "warm_up"), ("잠깐 앉고 싶어", "quick_sit")])
def test_guess_button(text, button):
    assert guess_button(text) == button


def test_unsupported_claim_replaced_with_rule_reason():
    # 실제로 나온 문장: '난방'은 장소 데이터에 없는 사실
    g = gw({"reasons": [{"id": "clim-1", "reason": "실내이며 난방이 가능합니다."}, {"id": "lib-1", "reason": "도서관, 22시까지"}, {"id": "lib-2", "reason": "Free wifi"}]})
    r = run(g, situation="warm_up")
    by_id = {p["id"]: p["reason"] for p in r["places"]}
    assert by_id["clim-1"] == "도보 4분, 실내 · 20:00까지 열려요"
    assert by_id["lib-1"] == "도서관, 22시까지"
    assert "wifi" not in by_id["lib-2"].lower()


def test_wants_does_not_include_needs():
    from app.recommend import BUTTONS, _explain_input
    data = _explain_input(CARDS[:1], BUTTONS["warm_up"], "ko")
    assert "needs" not in data["wants"]


def test_unclear_access_not_recommended():
    unclear = dict(CARDS[1], id="small-lib", access="check", walk_min=1)
    r = recommend(lat=0, lon=0, now=NOW, search=lambda *a: [unclear, dict(CARDS[1])], gateway=gw(reasons_for("lib-1")), situation="study")
    assert [p["id"] for p in r["places"]] == ["lib-1"]


def test_explain_input_uses_english_name_for_en():
    from app.llm.schemas import Conditions
    from app.recommend import _explain_input
    card = {"id": "clim-285", "name": "KT매장 안암동 안암역점", "name_en": "KT Store Anam Station Branch",
            "category": "climate_shelter", "indoor": True, "walk_min": 1, "status": "open", "closes_at": "20:00"}
    assert _explain_input([card], Conditions(), "en")["places"][0]["name"] == "KT Store Anam Station Branch"
    assert _explain_input([card], Conditions(), "ko")["places"][0]["name"] == "KT매장 안암동 안암역점"
