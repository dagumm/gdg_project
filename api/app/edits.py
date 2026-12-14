"""정보 수정 제안(12/14 추가). 와이어프레임 '잘못된 정보 수정하기' 화면.

- 로그인한 사용자만 보낼 수 있다. 바로 반영하지 않고 pending으로 쌓는다.
- 검토는 `python -m app.review`(API 파드 안에서)로 한다. 승인하면 사진과 한 줄 코멘트가
  장소 상세에 보인다. 운영시간·편의 요소·출처는 승인해도 자동으로 바뀌지 않는다:
  검토한 사람이 pipeline/overrides.json에 옮겨 적는다(공공데이터 + 데스크 조사 원칙 유지).
- 사진은 다시 인코딩해 위치정보(EXIF GPS 등)를 지우고 긴 변 1600px JPEG로 줄여 PHOTO_DIR에 저장한다.
"""
import io
import logging
import os
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from . import places as P
from .accounts import current_user
from .ratelimit import limit

log = logging.getLogger(__name__)

MAX_PHOTOS = 4
MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600
COMMENT_MAX = 100  # "한 줄 코멘트 (100자)"
TEXT_MAX = 100
# 편의 요소 선택지. 앱은 이 값으로 체크 목록을 만들고 한·영 이름을 붙인다
AMENITIES = ("backrest", "outlet", "wifi", "restroom", "water", "heating")
FILE_RE_CHARS = set("0123456789abcdef")


def photo_dir() -> Path:
    return Path(os.environ.get("PHOTO_DIR", "/data/photos"))


# ---------- 사진 ----------


def clean_photo(raw: bytes) -> bytes:
    """사진을 다시 인코딩한다: 방향만 바로잡고 EXIF(위치 등)는 버리고, 긴 변 1600px JPEG."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = 40_000_000  # 압축 폭탄 방지
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ("JPEG", "PNG", "WEBP", "MPO"):
                raise HTTPException(415, "unsupported_photo")
            if im.format in ("JPEG", "MPO"):
                im.draft("RGB", (MAX_SIDE * 2, MAX_SIDE * 2))  # 큰 사진은 줄여서 읽어 메모리를 아낀다
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGB")
            im.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=82, optimize=True)  # exif를 넘기지 않으므로 메타데이터가 남지 않는다
            return out.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as e:
        raise HTTPException(415, "unsupported_photo") from e


def remove_files(names: list[str]) -> None:
    for n in names:
        try:
            (photo_dir() / n).unlink(missing_ok=True)
        except OSError as e:
            log.warning("사진 파일 삭제 실패 %s: %s", n, e)


def _valid_name(name: str) -> bool:
    stem, _, ext = name.partition(".")
    return ext == "jpg" and len(stem) == 32 and set(stem) <= FILE_RE_CHARS


# ---------- 저장소(DB) ----------


class PgEdits:
    def __init__(self, pool):
        self.pool = pool

    def place_exists(self, place_id: str) -> bool:
        with self.pool.connection() as conn:
            return conn.execute("SELECT 1 FROM places WHERE id = %s", (place_id,)).fetchone() is not None

    def create(self, place_id, user_id, fields: dict, files: list[str]) -> int:
        with self.pool.connection() as conn:
            eid = conn.execute(
                """INSERT INTO place_edits (place_id, user_id, hours_text, amenities, source_text, comment)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                (place_id, user_id, fields.get("hours_text"), fields.get("amenities"),
                 fields.get("source_text"), fields.get("comment")),
            ).fetchone()["id"]
            for f in files:
                conn.execute("INSERT INTO place_photos (edit_id, file) VALUES (%s, %s)", (eid, f))
        return eid

    def is_public_photo(self, name: str) -> bool:
        with self.pool.connection() as conn:
            return conn.execute(
                """SELECT 1 FROM place_photos ph JOIN place_edits e ON e.id = ph.edit_id
                   WHERE ph.file = %s AND e.status = 'approved'""",
                (name,),
            ).fetchone() is not None

    def public_extras(self, place_id: str) -> dict:
        """상세 화면에 붙일 승인된 사진(최근 12장)과 코멘트(최근 5개)."""
        with self.pool.connection() as conn:
            photos = conn.execute(
                """SELECT ph.file FROM place_photos ph JOIN place_edits e ON e.id = ph.edit_id
                   WHERE e.place_id = %s AND e.status = 'approved'
                   ORDER BY e.reviewed_at DESC NULLS LAST, ph.id DESC LIMIT 12""",
                (place_id,),
            ).fetchall()
            comments = conn.execute(
                """SELECT e.comment, u.nickname, e.created_at FROM place_edits e JOIN users u ON u.id = e.user_id
                   WHERE e.place_id = %s AND e.status = 'approved' AND e.comment IS NOT NULL
                   ORDER BY e.created_at DESC LIMIT 5""",
                (place_id,),
            ).fetchall()
        return {
            "photos": [f"/v1/photos/{r['file']}" for r in photos],
            "comments": [
                {"text": r["comment"], "nickname": r["nickname"],
                 "created_at": r["created_at"].astimezone(P.KST).isoformat(timespec="seconds")}
                for r in comments
            ],
        }

    def user_files(self, user_id: int) -> list[str]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                """SELECT ph.file FROM place_photos ph JOIN place_edits e ON e.id = ph.edit_id
                   WHERE e.user_id = %s""",
                (user_id,),
            ).fetchall()
        return [r["file"] for r in rows]


def get_edits():
    return PgEdits(P.pool())


def extras_or_empty(place_id: str, store=None) -> dict:
    """테이블이 아직 없거나(배포 직후 --init 전) DB 오류여도 상세 화면은 깨지지 않게."""
    try:
        return (store or get_edits()).public_extras(place_id)
    except Exception as e:
        log.warning("상세 사진·코멘트 조회 실패(%s): %s", place_id, e)
        return {"photos": [], "comments": []}


# ---------- 경로 ----------

router = APIRouter()


def _text(v: str | None, field: str, max_len: int = TEXT_MAX) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    if len(v) > max_len:
        raise HTTPException(422, f"{field}_too_long")
    return v or None


@router.post("/v1/places/{place_id}/edits", status_code=201,
             dependencies=[Depends(limit("edits", "RATE_EDITS", 5))])
async def create_edit(
    place_id: str,
    hours: str | None = Form(None, description="운영시간, 예: 평일 09:00~18:00 (100자 이내)"),
    amenities: str | None = Form(None, description=f"편의 요소, 쉼표로 구분: {','.join(AMENITIES)}"),
    source: str | None = Form(None, description="출처 (100자 이내)"),
    comment: str | None = Form(None, description="한 줄 코멘트 (100자 이내)"),
    photos: list[UploadFile] = File(default=[], description="내부 사진 최대 4장 (JPEG·PNG·WebP, 장당 8MB)"),
    user=Depends(current_user),
    store=Depends(get_edits),
):
    fields = {
        "hours_text": _text(hours, "hours"),
        "source_text": _text(source, "source"),
        "comment": _text(comment, "comment", COMMENT_MAX),
    }
    if amenities is not None:
        items = list(dict.fromkeys(a.strip() for a in amenities.split(",") if a.strip()))
        unknown = [a for a in items if a not in AMENITIES]
        if unknown:
            raise HTTPException(422, "unknown_amenities")
        fields["amenities"] = items
    photos = [p for p in photos if p.filename]
    if len(photos) > MAX_PHOTOS:
        raise HTTPException(422, "too_many_photos")
    if not any(v is not None for v in fields.values()) and not photos:
        raise HTTPException(422, "empty_edit")
    if not store.place_exists(place_id):
        raise HTTPException(404, "place_not_found")

    cleaned = []
    for p in photos:
        raw = await p.read(MAX_PHOTO_BYTES + 1)
        if len(raw) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "photo_too_large")
        cleaned.append(clean_photo(raw))

    names = []
    try:
        photo_dir().mkdir(parents=True, exist_ok=True)
        for data in cleaned:
            name = f"{secrets.token_hex(16)}.jpg"
            (photo_dir() / name).write_bytes(data)
            names.append(name)
        edit_id = store.create(place_id, user["id"], fields, names)
    except Exception:
        remove_files(names)  # DB 저장이 실패하면 써 둔 파일도 지운다
        raise
    return {"id": edit_id, "status": "pending", "photos": len(names)}


@router.get("/v1/photos/{name}")
def get_photo(name: str, store=Depends(get_edits)):
    """승인된 사진만 보여 준다. 검토 전 사진은 404."""
    if not _valid_name(name) or not store.is_public_photo(name):
        raise HTTPException(404, "photo_not_found")
    path = photo_dir() / name
    if not path.is_file():
        raise HTTPException(404, "photo_not_found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})
