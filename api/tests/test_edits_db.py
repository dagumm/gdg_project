"""정보 수정 제안 저장소·검토 도구를 실제 DB로 확인한다(places가 적재된 DB 필요)."""
import secrets

from app import accounts as A
from app import edits as ED
from app import places as P
from app import review


def _place_id():
    with P.pool().connection() as conn:
        return conn.execute("SELECT id FROM places ORDER BY id LIMIT 1").fetchone()["id"]


def test_edit_review_and_account_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    accounts, store = A.PgAccounts(P.pool()), ED.PgEdits(P.pool())
    user = accounts.create_user(f"e-{secrets.token_hex(4)}@example.com", "x", "리뷰어")
    pid = _place_id()
    try:
        assert store.place_exists(pid) and not store.place_exists("no-such-place")
        photo = f"{secrets.token_hex(16)}.jpg"
        (tmp_path / photo).write_bytes(b"jpg")
        eid = store.create(pid, user["id"], {"comment": "조용해요", "amenities": ["backrest"]}, [photo])

        assert not store.is_public_photo(photo)
        assert store.public_extras(pid)["photos"].count(f"/v1/photos/{photo}") == 0
        review.set_status(eid, "approved")
        assert store.is_public_photo(photo)
        extras = store.public_extras(pid)
        assert f"/v1/photos/{photo}" in extras["photos"]
        assert any(c["text"] == "조용해요" and c["nickname"] == "리뷰어" for c in extras["comments"])
        assert store.user_files(user["id"]) == [photo]
    finally:
        accounts.delete(user["id"])
    assert not (tmp_path / photo).exists()  # 탈퇴하면 올린 사진 파일도 지운다
    assert not store.is_public_photo(photo)


def test_reject_removes_photo_files(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    accounts, store = A.PgAccounts(P.pool()), ED.PgEdits(P.pool())
    user = accounts.create_user(f"r-{secrets.token_hex(4)}@example.com", "x", "테스트")
    try:
        photo = f"{secrets.token_hex(16)}.jpg"
        (tmp_path / photo).write_bytes(b"jpg")
        eid = store.create(_place_id(), user["id"], {}, [photo])
        review.set_status(eid, "rejected")
        assert not (tmp_path / photo).exists() and not store.is_public_photo(photo)
    finally:
        accounts.delete(user["id"])
