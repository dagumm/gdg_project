"""계정 저장소(PgAccounts)를 실제 DB로 확인한다. CI처럼 places가 적재된 DB가 필요하다."""
import secrets

from app import accounts as A
from app import places as P


def _place_id():
    with P.pool().connection() as conn:
        return conn.execute("SELECT id FROM places ORDER BY id LIMIT 1").fetchone()["id"]


def test_pg_accounts_roundtrip():
    store = A.PgAccounts(P.pool())
    tag = secrets.token_hex(4)
    user = store.create_user(f"t-{tag}@example.com", A.hash_password("password1"), "테스트")
    try:
        try:
            store.create_user(f"t-{tag}@example.com", "x", "중복")
            raise AssertionError("같은 이메일로 두 번 가입되면 안 된다")
        except A.EmailTaken:
            pass
        assert store.find_by_email(f"t-{tag}@example.com")["id"] == user["id"]

        updated = store.update(user["id"], {"lang": "en", "prefs": ["indoor", "quiet"]})
        assert updated["lang"] == "en" and list(updated["prefs"]) == ["indoor", "quiet"]

        pid = _place_id()
        assert store.save_place(user["id"], pid) is True
        assert store.save_place(user["id"], pid) is True  # 이미 저장해도 그대로
        assert store.save_place(user["id"], "no-such-place") is False
        assert store.saved_ids(user["id"]) == [pid]
        store.unsave_place(user["id"], pid)
        assert store.saved_ids(user["id"]) == []
        store.save_place(user["id"], pid)
    finally:
        store.delete(user["id"])
    assert store.get(user["id"]) is None
    assert store.saved_ids(user["id"]) == []  # 계정과 함께 지워진다


def test_pg_kakao_upsert():
    store = A.PgAccounts(P.pool())
    kid = "test-" + secrets.token_hex(4)
    user, is_new = store.upsert_kakao(kid, "카카오")
    try:
        assert is_new and user["email"] is None and user["kakao_id"] == kid
        again, is_new = store.upsert_kakao(kid, "다른 이름")
        assert not is_new and again["id"] == user["id"] and again["nickname"] == "카카오"
    finally:
        store.delete(user["id"])
