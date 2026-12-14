"""정보 수정 제안 API(12/14). DB 없이 저장소를 바꿔 끼우고, 사진은 임시 폴더에 쓴다."""
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import accounts as A
from app import edits as ED
from app.main import app

client = TestClient(app)


class MemEdits:
    def __init__(self):
        self.edits = []
        self.public: set[str] = set()

    def place_exists(self, pid):
        return pid == "lib-1"

    def create(self, place_id, user_id, fields, files):
        self.edits.append({"place_id": place_id, "user_id": user_id, "fields": fields, "files": files})
        return len(self.edits)

    def is_public_photo(self, name):
        return name in self.public


def jpeg_with_gps(size=(3000, 2000)) -> bytes:
    im = Image.new("RGB", size, (120, 160, 90))
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (37.0, 35.0, 30.0), 3: "E", 4: (127.0, 2.0, 10.0)}  # GPS 정보
    exif[0x010F] = "PhoneMaker"
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTH_SECRET", "test-secret-0123456789")
    monkeypatch.setenv("RATE_EDITS", "0")
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    store = MemEdits()
    user = {"id": 7, "email": "a@b.co", "kakao_id": None, "nickname": "수민", "lang": "ko", "prefs": []}
    app.dependency_overrides[ED.get_edits] = lambda: store
    app.dependency_overrides[A.get_accounts] = lambda: type("S", (), {"get": lambda self, uid: user if uid == 7 else None})()
    yield store, tmp_path, {"Authorization": f"Bearer {A.make_token(7)}"}
    app.dependency_overrides.clear()


def post(h, data=None, files=None, place="lib-1"):
    return client.post(f"/v1/places/{place}/edits", headers=h, data=data or {}, files=files or [])


def test_edit_with_fields_and_photo(env):
    store, folder, h = env
    r = post(h, data={"hours": "  평일 09:00~18:00 ", "amenities": "backrest,outlet,backrest",
                      "comment": "오후에는 조용한 공간이네요."},
             files=[("photos", ("a.jpg", jpeg_with_gps(), "image/jpeg"))])
    assert r.status_code == 201
    assert r.json() == {"id": 1, "status": "pending", "photos": 1}
    e = store.edits[0]
    assert e["user_id"] == 7 and e["fields"]["hours_text"] == "평일 09:00~18:00"
    assert e["fields"]["amenities"] == ["backrest", "outlet"]
    saved = folder / e["files"][0]
    with Image.open(saved) as im:
        assert im.format == "JPEG" and max(im.size) == ED.MAX_SIDE
        assert len(im.getexif()) == 0  # 위치·기기 정보가 남지 않는다


def test_edit_needs_login_and_content(env):
    store, _, h = env
    assert post({}, data={"comment": "hi"}).status_code == 401
    r = post(h)
    assert r.status_code == 422 and r.json() == {"detail": "empty_edit"}
    assert post(h, data={"comment": "가" * 101}).json() == {"detail": "comment_too_long"}
    assert post(h, data={"amenities": "sofa"}).json() == {"detail": "unknown_amenities"}
    assert post(h, data={"comment": "hi"}, place="nope").status_code == 404
    assert store.edits == []


def test_photo_limits(env):
    store, folder, h = env
    five = [("photos", (f"{i}.jpg", jpeg_with_gps((50, 50)), "image/jpeg")) for i in range(5)]
    assert post(h, files=five).json() == {"detail": "too_many_photos"}
    r = post(h, files=[("photos", ("x.jpg", b"not an image", "image/jpeg"))])
    assert r.status_code == 415 and r.json() == {"detail": "unsupported_photo"}
    big = [("photos", ("big.jpg", b"0" * (ED.MAX_PHOTO_BYTES + 1), "image/jpeg"))]
    assert post(h, files=big).status_code == 413
    assert store.edits == [] and list(folder.iterdir()) == []


def test_files_removed_when_db_fails(env):
    store, folder, h = env

    def broken(*a):
        raise RuntimeError("db down")

    store.create = broken
    with pytest.raises(RuntimeError):
        post(h, files=[("photos", ("a.jpg", jpeg_with_gps((40, 40)), "image/jpeg"))])
    assert list(folder.iterdir()) == []


def test_only_approved_photos_served(env):
    store, folder, h = env
    post(h, files=[("photos", ("a.jpg", jpeg_with_gps((40, 40)), "image/jpeg"))])
    name = store.edits[0]["files"][0]
    assert client.get(f"/v1/photos/{name}").status_code == 404  # 검토 전
    store.public.add(name)
    r = client.get(f"/v1/photos/{name}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    for bad in ("../secret.env", "x.jpg", "A" * 32 + ".jpg"):
        assert client.get(f"/v1/photos/{bad}").status_code == 404


def test_extras_fallback_when_tables_missing():
    class Broken:
        def public_extras(self, pid):
            raise RuntimeError("relation place_edits does not exist")

    assert ED.extras_or_empty("lib-1", Broken()) == {"photos": [], "comments": []}
