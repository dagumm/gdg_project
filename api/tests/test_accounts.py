"""계정 API(12/14). DB와 카카오 서버 없이 돌도록 저장소·카카오 호출을 바꿔 끼운다."""
import pytest
from fastapi.testclient import TestClient

from app import accounts as A
from app.main import app

client = TestClient(app)
PLACES = {"lib-1", "lib-2"}


class MemAccounts:
    def __init__(self):
        self.users: dict[int, dict] = {}
        self.saved: list[tuple[int, str]] = []

    def _new(self, **kw):
        uid = len(self.users) + 1
        u = {"id": uid, "email": None, "kakao_id": None, "password_hash": None, "lang": "ko", "prefs": [], **kw}
        self.users[uid] = u
        return u

    def create_user(self, email, password_hash, nickname):
        if any(u["email"] == email for u in self.users.values()):
            raise A.EmailTaken
        return self._new(email=email, password_hash=password_hash, nickname=nickname)

    def find_by_email(self, email):
        return next((u for u in self.users.values() if u["email"] == email), None)

    def get(self, uid):
        return self.users.get(uid)

    def upsert_kakao(self, kakao_id, nickname):
        for u in self.users.values():
            if u["kakao_id"] == kakao_id:
                return u, False
        return self._new(kakao_id=kakao_id, nickname=nickname), True

    def update(self, uid, fields):
        self.users[uid].update(fields)
        return self.users[uid]

    def delete(self, uid):
        self.users.pop(uid, None)
        self.saved = [s for s in self.saved if s[0] != uid]

    def saved_ids(self, uid):
        return [p for u, p in reversed(self.saved) if u == uid]

    def save_place(self, uid, pid):
        if pid not in PLACES:
            return False
        if (uid, pid) not in self.saved:
            self.saved.append((uid, pid))
        return True

    def unsave_place(self, uid, pid):
        self.saved = [s for s in self.saved if s != (uid, pid)]


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-secret-0123456789")
    monkeypatch.setenv("RATE_AUTH", "0")
    monkeypatch.setenv("KAKAO_REST_KEY", "rest-key")
    monkeypatch.setenv("KAKAO_REDIRECT_URIS", "https://freeseat.duckdns.org/,http://localhost:5173/")
    s = MemAccounts()
    app.dependency_overrides[A.get_accounts] = lambda: s
    app.dependency_overrides[A.get_kakao] = lambda: lambda code, uri: ("k-" + code, "카카오 친구")
    app.dependency_overrides[A.get_card_builder] = lambda: lambda ids, lat, lon, now: [
        {"id": i, "walk_min": None if lat is None else 3} for i in ids
    ]
    yield s
    app.dependency_overrides.clear()


def signup(email="Dg@Example.com", password="password1", nickname="  다검  "):
    return client.post("/v1/auth/signup", json={"email": email, "password": password, "nickname": nickname})


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_password_hash_roundtrip():
    h = A.hash_password("secret-pw")
    assert "secret-pw" not in h
    assert A.verify_password("secret-pw", h)
    assert not A.verify_password("wrong-pw", h)
    assert not A.verify_password("x", None)


def test_token_signed_and_expires(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-secret-0123456789")
    t = A.make_token(7, now=1000)
    assert A.read_token(t, now=1001) == 7
    assert A.read_token(t, now=1000 + A.TOKEN_TTL_SEC + 1) is None
    payload, sig = t.split(".")
    assert A.read_token(payload + "." + sig[:-2] + "AA", now=1001) is None
    monkeypatch.setenv("AUTH_SECRET", "another-secret-0123456789")
    assert A.read_token(t, now=1001) is None


def test_signup_then_login(store):
    r = signup()
    assert r.status_code == 201
    body = r.json()
    assert body["is_new"] is True
    assert body["user"] == {"id": 1, "nickname": "다검", "email": "dg@example.com", "kakao": False,
                            "lang": "ko", "prefs": []}
    assert store.users[1]["password_hash"].startswith("scrypt$")

    r = client.post("/v1/auth/login", json={"email": "DG@example.com ", "password": "password1"})
    assert r.status_code == 200 and r.json()["is_new"] is False
    assert client.get("/v1/me", headers=auth(r.json()["token"])).json()["nickname"] == "다검"


def test_signup_rejects_duplicates_and_bad_input(store):
    signup()
    assert signup(email="dg@example.com").json() == {"detail": "email_taken"}
    assert signup(email="dg@example.com").status_code == 409
    assert signup(email="not-an-email").status_code == 422
    assert signup(email="a@b.co", password="short").status_code == 422
    assert signup(email="a@b.co", nickname="   ").status_code == 422
    assert signup(email="a@b.co", nickname="가" * 21).status_code == 422


def test_login_wrong_password_or_unknown_email(store):
    signup()
    for email, pw in (("dg@example.com", "wrong-pass"), ("nobody@example.com", "password1")):
        r = client.post("/v1/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 401 and r.json() == {"detail": "invalid_credentials"}


def test_auth_needs_secret(store, monkeypatch):
    monkeypatch.delenv("AUTH_SECRET")
    r = signup()
    assert r.status_code == 503 and r.json() == {"detail": "auth_not_configured"}
    assert store.users == {}


def test_me_requires_valid_token(store):
    assert client.get("/v1/me").status_code == 401
    assert client.get("/v1/me", headers=auth("garbage")).status_code == 401
    token = signup().json()["token"]
    store.delete(1)  # 탈퇴한 계정의 토큰은 못 쓴다
    assert client.get("/v1/me", headers=auth(token)).status_code == 401


def test_update_me_onboarding(store):
    token = signup().json()["token"]
    r = client.patch("/v1/me", headers=auth(token), json={"lang": "en", "prefs": ["indoor", "quiet", "indoor"]})
    assert r.status_code == 200
    assert r.json()["lang"] == "en" and r.json()["prefs"] == ["indoor", "quiet"]
    r = client.patch("/v1/me", headers=auth(token), json={"nickname": "수민"})
    assert r.json()["nickname"] == "수민" and r.json()["lang"] == "en"
    bad = (
        {"prefs": ["indoor", "quiet", "backrest", "long_stay"]},  # 최대 3개
        {"prefs": ["free"]},
        {"lang": "jp"},
    )
    for body in bad:
        assert client.patch("/v1/me", headers=auth(token), json=body).status_code == 422


def test_kakao_url_checks_redirect(store):
    ok = "https://freeseat.duckdns.org/"
    r = client.get("/v1/auth/kakao/url", params={"redirect_uri": ok, "state": "abcdefgh12"})
    assert r.status_code == 200
    url = r.json()["url"]
    assert url.startswith("https://kauth.kakao.com/oauth/authorize?") and "client_id=rest-key" in url
    assert "state=abcdefgh12" in url
    r = client.get("/v1/auth/kakao/url", params={"redirect_uri": "https://evil.example/cb", "state": "abcdefgh12"})
    assert r.status_code == 400 and r.json() == {"detail": "bad_redirect_uri"}


def test_kakao_login_creates_then_reuses_user(store):
    body = {"code": "abc", "redirect_uri": "https://freeseat.duckdns.org/"}
    first = client.post("/v1/auth/kakao", json=body).json()
    assert first["is_new"] is True
    assert first["user"]["kakao"] is True and first["user"]["nickname"] == "카카오 친구"
    again = client.post("/v1/auth/kakao", json=body).json()
    assert again["is_new"] is False and again["user"]["id"] == first["user"]["id"]
    bad = client.post("/v1/auth/kakao", json={**body, "redirect_uri": "https://evil.example/cb"})
    assert bad.status_code == 400


def test_kakao_nickname_fallback():
    assert A._kakao_nickname(None) == "사용자"
    assert A._kakao_nickname("  ") == "사용자"
    assert A._kakao_nickname("가" * 30) == "가" * 20


def test_kakao_not_configured(store, monkeypatch):
    monkeypatch.delenv("KAKAO_REST_KEY")
    r = client.get("/v1/auth/kakao/url",
                   params={"redirect_uri": "https://freeseat.duckdns.org/", "state": "abcdefgh12"})
    assert r.status_code == 503 and r.json() == {"detail": "kakao_not_configured"}


def test_saved_places(store):
    token = signup().json()["token"]
    h = auth(token)
    assert client.put("/v1/me/saved/lib-1", headers=h).status_code == 204
    assert client.put("/v1/me/saved/lib-2", headers=h).status_code == 204
    assert client.put("/v1/me/saved/lib-2", headers=h).status_code == 204  # 두 번 저장해도 하나
    r = client.put("/v1/me/saved/nope", headers=h)
    assert r.status_code == 404 and r.json() == {"detail": "place_not_found"}

    places = client.get("/v1/me/saved", headers=h).json()["places"]
    assert [p["id"] for p in places] == ["lib-2", "lib-1"]  # 최근에 저장한 순
    assert places[0]["walk_min"] is None
    near = client.get("/v1/me/saved", headers=h, params={"lat": 37.59, "lon": 127.03}).json()["places"]
    assert near[0]["walk_min"] == 3

    assert client.delete("/v1/me/saved/lib-2", headers=h).status_code == 204
    assert [p["id"] for p in client.get("/v1/me/saved", headers=h).json()["places"]] == ["lib-1"]
    assert client.get("/v1/me/saved").status_code == 401


def test_delete_account_removes_saved(store):
    token = signup().json()["token"]
    client.put("/v1/me/saved/lib-1", headers=auth(token))
    assert client.delete("/v1/me", headers=auth(token)).status_code == 204
    assert store.users == {} and store.saved == []
    assert client.get("/v1/me", headers=auth(token)).status_code == 401
