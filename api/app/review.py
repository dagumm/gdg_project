"""정보 수정 제안 검토 도구. API 파드 안에서 실행한다.

  kubectl -n free-seat exec deploy/api -- python -m app.review list
  kubectl -n free-seat exec deploy/api -- python -m app.review approve 12
  kubectl -n free-seat exec deploy/api -- python -m app.review reject 13

승인하면 사진과 코멘트가 장소 상세에 보인다. 운영시간·편의 요소·출처 제안은 자동 반영되지 않으니,
확인한 뒤 pipeline/overrides.json에 옮기고 apply_overrides.py → load_places.py로 반영한다.
사진을 눈으로 보려면: kubectl -n free-seat cp <api 파드>:/data/photos/<파일> ./<파일>
"""
import argparse
import json

from . import edits
from . import places as P


def list_pending() -> None:
    with P.pool().connection() as conn:
        rows = conn.execute(
            """SELECT e.id, e.place_id, p.name, u.nickname, e.hours_text, e.amenities, e.source_text,
                      e.comment, e.created_at,
                      COALESCE(array_agg(ph.file) FILTER (WHERE ph.file IS NOT NULL), '{}') AS files
               FROM place_edits e JOIN places p ON p.id = e.place_id JOIN users u ON u.id = e.user_id
               LEFT JOIN place_photos ph ON ph.edit_id = e.id
               WHERE e.status = 'pending' GROUP BY e.id, p.name, u.nickname ORDER BY e.created_at"""
        ).fetchall()
    if not rows:
        print("검토할 제안이 없어요.")
    for r in rows:
        print(f"#{r['id']}  {r['place_id']} {r['name']}  (by {r['nickname']}, {r['created_at']:%m-%d %H:%M})")
        for label, key in (("운영시간", "hours_text"), ("편의 요소", "amenities"), ("출처", "source_text"),
                           ("코멘트", "comment")):
            if r[key]:
                print(f"    {label}: {r[key]}")
        for f in r["files"]:
            print(f"    사진: {edits.photo_dir() / f}")
        override = {k: v for k, v in (("hours_note", r["hours_text"]), ("amenities", r["amenities"]),
                                      ("source_note", r["source_text"])) if v}
        if override:
            print(f"    overrides.json 참고: {json.dumps({r['place_id']: override}, ensure_ascii=False)}")


def set_status(edit_id: int, status: str) -> None:
    with P.pool().connection() as conn:
        row = conn.execute(
            "UPDATE place_edits SET status = %s, reviewed_at = now() WHERE id = %s RETURNING id",
            (status, edit_id),
        ).fetchone()
        files = [] if status != "rejected" else [
            r["file"] for r in conn.execute("SELECT file FROM place_photos WHERE edit_id = %s", (edit_id,)).fetchall()
        ]
    if not row:
        print(f"#{edit_id} 제안이 없어요.")
        return
    if files:
        edits.remove_files(files)  # 거절한 사진은 보관할 이유가 없다
    print(f"#{edit_id} → {status}")


def main() -> None:
    ap = argparse.ArgumentParser(description="정보 수정 제안 검토")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="검토 대기 목록")
    for name in ("approve", "reject"):
        sp = sub.add_parser(name)
        sp.add_argument("id", type=int)
    a = ap.parse_args()
    if a.cmd == "list":
        list_pending()
    else:
        set_status(a.id, "approved" if a.cmd == "approve" else "rejected")


if __name__ == "__main__":
    main()
