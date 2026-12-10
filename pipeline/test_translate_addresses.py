import io
import json

import translate_addresses as T


def test_keyword_keeps_road_and_number_only():
    assert T.keyword("서울 성북구 고려대로 91-1 (안암동5가)") == "서울특별시 성북구 고려대로 91-1"
    assert T.keyword("서울시 성북구 보문사길 20") == "서울특별시 성북구 보문사길 20"
    assert T.keyword("서울 동대문구 장한로 3 1층 KT매장 (장안동, 승원빌딩)") == "서울특별시 동대문구 장한로 3"
    assert T.keyword("서울특별시 성북구 삼선교로 54 본교회 3층") == "서울특별시 성북구 삼선교로 54"
    assert T.keyword("서울특별시 동대문구 경희대로3길 56 연화사 1층 ") == "서울특별시 동대문구 경희대로3길 56"
    # 도로명 사이가 띄어져 있어도 'OO로N길 번호'로 묶는다
    assert T.keyword("서울시 동대문구 사가정로 2길 59 답십리교회 지하1층") == "서울특별시 동대문구 사가정로2길 59"
    assert T.keyword("서울특별시 성북구 화랑로 38길 21") == "서울특별시 성북구 화랑로38길 21"
    assert T.keyword("서울특별시 성북구 삼선교로16길59") == "서울특별시 성북구 삼선교로16길 59"


def fake_opener(payload):
    def opener(url, timeout):
        return io.StringIO(json.dumps(payload))
    return opener


def test_lookup_reads_road_addr():
    ok = {"results": {"common": {"errorCode": "0"}, "juso": [{"roadAddr": "91-1 Goryeo-daero, Seongbuk-gu, Seoul"}]}}
    assert T.lookup("x", "k", fake_opener(ok)) == "91-1 Goryeo-daero, Seongbuk-gu, Seoul"
    empty = {"results": {"common": {"errorCode": "0"}, "juso": []}}
    assert T.lookup("x", "k", fake_opener(empty)) is None


def test_apply_fills_and_clears():
    fc = {"features": [{"properties": {"address": "A"}}, {"properties": {"address": None}}]}
    assert T.apply(fc, {"A": "Eng A"}) == 1
    assert [f["properties"]["address_en"] for f in fc["features"]] == ["Eng A", None]
