"""계정(12/14 추가): 이메일 가입·로그인, 카카오 로그인, 내 정보, 저장한 장소.

- 비밀번호는 scrypt(표준 라이브러리) 해시로만 저장한다.
- 로그인하면 토큰을 준다. 앱은 `Authorization: Bearer <토큰>`으로 보낸다.
  토큰은 AUTH_SECRET으로 서명한 문자열이라 DB 없이 검증한다(유효기간 30일).
  AUTH_SECRET이 없으면 계정 API는 503을 돌려준다(파드마다 다른 키로 서명하는 사고를 막기 위해).
- 오류는 앱이 한·영 문구로 바꿔 보여 줄 수 있게 `detail`에 코드로 준다:
  email_taken, invalid_credentials, unauthorized, kakao_failed, kakao_not_configured,
  bad_redirect_uri, auth_not_configured, place_not_found.
- 저장소(DB)와 카카오 호출은 Depends로 바꿔 끼울 수 있다(테스트는 DB 없이 돈다).
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator

from . import places as P
from .prefs import PREFS
from .ratelimit import limit

TOKEN_TTL_SEC = 30 * 24 * 3600
MAX_PREFS = 3  # 온보딩: "최대 3개까지 선택할 수 있어요"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# ---------- 비밀번호 ----------

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    try:
        algo, n, r, p, salt, dk = (stored or "").split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(bytes.fromhex(dk)))
        return hmac.compare_digest(got.hex(), dk)
    except ValueError:
        return False


# 없는 이메일로 로그인해도 비밀번호 확인과 비슷한 시간이 걸리게(가입 여부를 시간으로 알 수 없게)
_DUMMY_HASH = hash_password(secrets.token_hex(8))

# ---------- 토큰 ----------


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _secret() -> bytes:
    s = os.environ.get("AUTH_SECRET", "")
    if len(s) < 16:
        raise HTTPException(503, "auth_not_configured")
    return s.encode()


def make_token(user_id: int, now: float | None = None) -> str:
    payload = _b64(json.dumps({"uid": user_id, "exp": int((now or time.time()) + TOKEN_TTL_SEC)}).encode())
    sig = _b64(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str, now: float | None = None) -> int | None:
    """서명과 유효기간이 맞으면 사용자 id, 아니면 None."""
    try:
        payload, sig = token.split(".")
        want = _b64(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, want):
            return None
        data = json.loads(_unb64(payload))
        if data["exp"] < (now or time.time()):
            return None
        return int(data["uid"])
    except (ValueError, KeyError, TypeError):
        return None


# ---------- 저장소(DB) ----------


class EmailTaken(Exception):
    pass


USER_COLUMNS = "id, email, kakao_id, nickname, lang, prefs, password_hash"


class PgAccounts:
    def __init__(self, pool):
        self.pool = pool

    def _one(self, sql, args=()):
        with self.pool.connection() as conn:
            return conn.execute(sql, args).fetchone()

    def create_user(self, email: str, password_hash: str, nickname: str) -> dict:
        import psycopg

        try:
            return self._one(
                f"INSERT INTO users (email, password_hash, nickname) VALUES (%s, %s, %s) RETURNING {USER_COLUMNS}",
                (email, password_hash, nickname),
            )
        except psycopg.errors.UniqueViolation as e:
            raise EmailTaken from e

    def find_by_email(self, email: str) -> dict | None:
        return self._one(f"SELECT {USER_COLUMNS} FROM users WHERE email = %s", (email,))

    def get(self, user_id: int) -> dict | None:
        return self._one(f"SELECT {USER_COLUMNS} FROM users WHERE id = %s", (user_id,))

    def upsert_kakao(self, kakao_id: str, nickname: str) -> tuple[dict, bool]:
        """카카오 회원번호로 찾고, 없으면 만든다. (사용자, 새로 만들었는지)."""
        row = self._one(
            f"""INSERT INTO users (kakao_id, nickname) VALUES (%s, %s)
                ON CONFLICT (kakao_id) DO NOTHING RETURNING {USER_COLUMNS}""",
            (kakao_id, nickname),
        )
        if row:
            return row, True
        return self._one(f"SELECT {USER_COLUMNS} FROM users WHERE kakao_id = %s", (kakao_id,)), False

    def update(self, user_id: int, fields: dict) -> dict | None:
        cols = [c for c in ("nickname", "lang", "prefs") if c in fields]
        if not cols:
            return self.get(user_id)
        sets = ", ".join(f"{c} = %s" for c in cols)
        return self._one(
            f"UPDATE users SET {sets} WHERE id = %s RETURNING {USER_COLUMNS}",
            (*[fields[c] for c in cols], user_id),
        )

    def delete(self, user_id: int) -> None:
        """탈퇴: 계정과 저장한 장소·수정 제안(DB에서 함께 삭제), 올린 사진 파일까지 지운다."""
        from . import edits

        files = edits.PgEdits(self.pool).user_files(user_id)
        self._one("DELETE FROM users WHERE id = %s RETURNING id", (user_id,))
        edits.remove_files(files)

    def saved_ids(self, user_id: int) -> list[str]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT place_id FROM saved_places WHERE user_id = %s ORDER BY created_at DESC, place_id",
                (user_id,),
            ).fetchall()
        return [r["place_id"] for r in rows]

    def save_place(self, user_id: int, place_id: str) -> bool:
        """저장했으면 True, 없는 장소면 False. 이미 저장한 장소도 True."""
        import psycopg

        try:
            self._one(
                "INSERT INTO saved_places (user_id, place_id) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING 1",
                (user_id, place_id),
            )
            return True
        except psycopg.errors.ForeignKeyViolation:
            return False

    def unsave_place(self, user_id: int, place_id: str) -> None:
        self._one("DELETE FROM saved_places WHERE user_id = %s AND place_id = %s RETURNING 1", (user_id, place_id))


def get_accounts():
    return PgAccounts(P.pool())


# ---------- 카카오 로그인 ----------

KAKAO_AUTH_URL = "https://kauth.kakao.com/oauth/authorize"
KAKAO_TOKEN_URL = "https://kauth.kakao.com/oauth/token"
KAKAO_ME_URL = "https://kapi.kakao.com/v2/user/me"


def kakao_redirect_uris() -> list[str]:
    return [u.strip() for u in os.environ.get("KAKAO_REDIRECT_URIS", "").split(",") if u.strip()]


def _kakao_key() -> str:
    key = os.environ.get("KAKAO_REST_KEY", "")
    if not key:
        raise HTTPException(503, "kakao_not_configured")
    return key


def _check_redirect(uri: str) -> None:
    if uri not in kakao_redirect_uris():
        raise HTTPException(400, "bad_redirect_uri")


def kakao_exchange(code: str, redirect_uri: str) -> tuple[str, str | None]:
    """인가 코드 → (카카오 회원번호, 닉네임). 실패하면 502 kakao_failed."""
    data = {"grant_type": "authorization_code", "client_id": _kakao_key(),
            "redirect_uri": redirect_uri, "code": code}
    if os.environ.get("KAKAO_CLIENT_SECRET"):
        data["client_secret"] = os.environ["KAKAO_CLIENT_SECRET"]
    try:
        with httpx.Client(timeout=5) as c:
            tok = c.post(KAKAO_TOKEN_URL, data=data)
            tok.raise_for_status()
            me = c.get(KAKAO_ME_URL, headers={"Authorization": f"Bearer {tok.json()['access_token']}"})
            me.raise_for_status()
            info = me.json()
    except (httpx.HTTPError, KeyError, ValueError) as e:
        raise HTTPException(502, "kakao_failed") from e
    profile = (info.get("kakao_account") or {}).get("profile") or {}
    nickname = profile.get("nickname") or (info.get("properties") or {}).get("nickname")
    return str(info["id"]), nickname


def get_kakao():
    return kakao_exchange


# ---------- 요청·응답 ----------


def _clean_nickname(v: str) -> str:
    v = " ".join(v.split())
    if not 1 <= len(v) <= 20:
        raise ValueError("닉네임은 1~20자")
    return v


def _kakao_nickname(v: str | None) -> str:
    """카카오 닉네임은 규칙과 다를 수 있어 잘라 쓴다. 동의 안 했으면 기본값(앱에서 바꿀 수 있음)."""
    v = " ".join((v or "").split())[:20]
    return v or "사용자"


class SignupIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=72)
    nickname: str

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("이메일 형식이 아니에요")
        return v

    @field_validator("nickname")
    @classmethod
    def _nick(cls, v):
        return _clean_nickname(v)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=72)


class KakaoIn(BaseModel):
    code: str = Field(min_length=1, max_length=512)
    redirect_uri: str = Field(max_length=300)


class MeIn(BaseModel):
    nickname: str | None = None
    lang: str | None = Field(default=None, pattern="^(ko|en)$")
    prefs: list[str] | None = Field(default=None, max_length=MAX_PREFS)

    @field_validator("nickname")
    @classmethod
    def _nick(cls, v):
        return None if v is None else _clean_nickname(v)

    @field_validator("prefs")
    @classmethod
    def _prefs(cls, v):
        if v is None:
            return v
        unknown = [p for p in v if p not in PREFS]
        if unknown:
            raise ValueError(f"unknown prefs: {', '.join(unknown)} (allowed: {', '.join(PREFS)})")
        return list(dict.fromkeys(v))


def public_user(u: dict) -> dict:
    return {
        "id": u["id"],
        "nickname": u["nickname"],
        "email": u.get("email"),
        "kakao": bool(u.get("kakao_id")),
        "lang": u.get("lang") or "ko",
        "prefs": list(u.get("prefs") or []),
    }


def _session(user: dict, is_new: bool) -> dict:
    return {"token": make_token(user["id"]), "user": public_user(user), "is_new": is_new}


def current_user(authorization: str | None = Header(None), store=Depends(get_accounts)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "unauthorized")
    uid = read_token(authorization[7:].strip())
    user = store.get(uid) if uid is not None else None
    if not user:
        raise HTTPException(401, "unauthorized")
    return user


def saved_cards(ids: list[str], lat: float | None, lon: float | None, now: datetime) -> list[dict]:
    """저장한 장소를 홈 카드와 같은 모양으로. 위치가 없으면 walk_min은 null."""
    holidays, cold = P.get_holidays(), P.cold_alert_active()
    cards = []
    for pid in ids:
        place = P.get_place(pid)
        if not place:
            continue
        status, closes_at = P.judge(place, now, holidays, cold)
        dist = P.distance_m(lat, lon, place["lat"], place["lon"]) if lat is not None and lon is not None else 0
        card = P.to_card(place, dist, status, closes_at, now)
        if lat is None or lon is None:
            card["walk_min"] = None
        cards.append(card)
    return cards


def get_card_builder():
    return saved_cards


# ---------- 경로 ----------

router = APIRouter()
auth_limit = [Depends(limit("auth", "RATE_AUTH", 10))]  # 비밀번호 대입 막기: IP당 분당 10회


@router.post("/v1/auth/signup", status_code=201, dependencies=auth_limit)
def signup(body: SignupIn, store=Depends(get_accounts)):
    _secret()  # 토큰을 못 만드는 상태면 계정부터 만들지 않는다
    try:
        user = store.create_user(body.email, hash_password(body.password), body.nickname)
    except EmailTaken:
        raise HTTPException(409, "email_taken") from None
    return _session(user, True)


@router.post("/v1/auth/login", dependencies=auth_limit)
def login(body: LoginIn, store=Depends(get_accounts)):
    _secret()
    user = store.find_by_email(body.email.strip().lower())
    ok = verify_password(body.password, user["password_hash"] if user else _DUMMY_HASH)
    if not (user and ok):
        raise HTTPException(401, "invalid_credentials")
    return _session(user, False)


@router.get("/v1/auth/kakao/url", dependencies=auth_limit)
def kakao_url(redirect_uri: str, state: str = Query(..., min_length=8, max_length=128)):
    """카카오 로그인 화면 주소. 앱은 state를 만들어 보관했다가, 돌아왔을 때 같은지 확인한다."""
    _check_redirect(redirect_uri)
    q = urlencode({"client_id": _kakao_key(), "redirect_uri": redirect_uri, "response_type": "code", "state": state})
    return {"url": f"{KAKAO_AUTH_URL}?{q}"}


@router.post("/v1/auth/kakao", dependencies=auth_limit)
def kakao_login(body: KakaoIn, store=Depends(get_accounts), exchange=Depends(get_kakao)):
    _secret()
    _check_redirect(body.redirect_uri)
    kakao_id, nickname = exchange(body.code, body.redirect_uri)
    user, is_new = store.upsert_kakao(kakao_id, _kakao_nickname(nickname))
    return _session(user, is_new)


@router.get("/v1/me")
def me(user=Depends(current_user)):
    return public_user(user)


@router.patch("/v1/me")
def update_me(body: MeIn, user=Depends(current_user), store=Depends(get_accounts)):
    fields = body.model_dump(exclude_none=True)
    return public_user(store.update(user["id"], fields))


@router.delete("/v1/me", status_code=204)
def delete_me(user=Depends(current_user), store=Depends(get_accounts)):
    store.delete(user["id"])
    return Response(status_code=204)


@router.get("/v1/me/saved")
def list_saved(
    lat: float | None = None,
    lon: float | None = None,
    at: str | None = Query(None, description="테스트용 시각, 예: 2026-12-02T14:00"),
    user=Depends(current_user),
    store=Depends(get_accounts),
    build=Depends(get_card_builder),
):
    now = datetime.now(P.KST)
    if at:
        now = datetime.fromisoformat(at)
        now = now if now.tzinfo else now.replace(tzinfo=P.KST)
    return {"places": build(store.saved_ids(user["id"]), lat, lon, now)}


@router.put("/v1/me/saved/{place_id}", status_code=204)
def save(place_id: str, user=Depends(current_user), store=Depends(get_accounts)):
    if not store.save_place(user["id"], place_id):
        raise HTTPException(404, "place_not_found")
    return Response(status_code=204)


@router.delete("/v1/me/saved/{place_id}", status_code=204)
def unsave(place_id: str, user=Depends(current_user), store=Depends(get_accounts)):
    store.unsave_place(user["id"], place_id)
    return Response(status_code=204)
