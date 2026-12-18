"""증분 인덱서.

    python index.py                 # VAULT(common.py) 인덱싱
    python index.py --target DIR    # VAULT 안의 하위 폴더만(재귀 *.md)
    python index.py --dry-run       # 대상 파일 목록·토큰 수만 출력 (API 호출 없음)
    python index.py --rebuild       # 전체 재구축 (대상 폴더·모델을 바꿨을 때)

색인 하나는 대상 폴더 하나를 담는다. 대상이나 모델을 바꾸면 --rebuild가 필요하다.
증분: 내용 해시가 같은 파일은 건너뜀. prune: 삭제·이름변경·제외된 파일의 벡터를 제거.
 끝에 FTS(BM25) 인덱스 생성 → 하이브리드 검색.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from lancedb.index import FTS

import common as C


def existing_hashes(tbl) -> dict[str, str]:
    rows = tbl.search().select(["doc_id", "fhash"]).limit(10_000_000).to_list()
    return {r["doc_id"]: r["fhash"] for r in rows}


def main() -> int:
    live = C.DB_DIR
    try:
        return _main()
    finally:
        C.DB_DIR = live     # 재구축이 중간에 멈춰도 설정을 되돌린다


def _main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=str(C.DEFAULT_TARGET))
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        print(f"폴더가 아닙니다: {target}", file=sys.stderr)
        return 2
    files = C.md_files(target)
    now, meta = C.settings(target), C.load_meta()
    if not files and meta != now:       # 같은 대상의 색인이 있으면 0건도 정상 갱신(모두 정리)
        print(f"색인할 .md가 없습니다: {target}", file=sys.stderr)
        return 2

    if args.dry_run:
        tokens = 0
        for f in files:
            tokens += sum(len(C._enc.encode(t, disallowed_special=()))
                          for _, t in C.md_chunk(C.read_doc(f)["content"]))
            print(f"  {f.relative_to(target)}")
        print(f"대상 {len(files)}개, 본문 약 {tokens:,}토큰. 이 본문이 임베딩 공급자에게 전송됩니다.")
        return 0

    # 표지 파일은 색인을 바꾸는 동안에만 있다. 표지가 없으면 db.old는 되살리지 않는다
    # (일부러 지운 색인이 지난 사본에서 돌아오면 안 된다)
    old, swapping = C.DB_DIR.with_name("db.old"), C.DB_DIR.with_name("db.swapping")
    if swapping.exists():
        if old.exists() and not (C.DB_DIR.exists() and any(C.DB_DIR.iterdir())):
            if C.DB_DIR.exists():       # 그 사이 검색이 만든 빈 폴더
                C.DB_DIR.rmdir()
            old.rename(C.DB_DIR)
            print("지난 재구축이 중간에 멈춰 기존 색인을 되살렸습니다.", file=sys.stderr)
        swapping.unlink()

    if not args.rebuild and C.TABLE in C.db().list_tables().tables and meta != now:
        print(f"기존 색인과 설정이 다릅니다.\n  기존: {meta}\n  지금: {now}\n"
              "바꾸려면 --rebuild 를 붙이세요(전체를 다시 임베딩합니다).", file=sys.stderr)
        return 2
    if files:
        C.embed(["연결 확인"])  # 키·네트워크 문제를 기존 색인을 지우기 전에 드러낸다

    live = C.DB_DIR
    if args.rebuild:        # 새 폴더에 끝까지 만든 뒤 바꾼다. 중간에 실패하면 기존 색인이 그대로 남는다
        C.DB_DIR = live.with_name("db.new")
        if C.DB_DIR.exists():       # 지난 시도의 찌꺼기를 못 지우면 멈춘다 (섞어 쓰지 않는다)
            shutil.rmtree(C.DB_DIR)
        print("rebuilding into a new index")
    tbl = C.open_table()
    if not args.rebuild:
        C.save_meta(now)
    have = existing_hashes(tbl)
    print(f"scanning {len(files)} md files under {target.name}/")

    seen_ids: set[str] = set()
    added = skipped = failed = chunks_total = 0
    for n, f in enumerate(files, 1):
        did = C.doc_id(str(f))
        seen_ids.add(did)           # 읽기에 실패해도 기존 색인은 남긴다
        try:
            doc = C.read_doc(f)
        except Exception as e:
            print(f"  ! read fail {f.name}: {e}", file=sys.stderr)
            failed += 1
            continue
        fh = C.file_hash(doc["raw"])
        if have.get(did) == fh:
            skipped += 1
            continue

        pieces = C.md_chunk(doc["content"])
        if not pieces:
            fallback = f"{doc['title']} {doc['tags']}".strip()
            if not fallback:
                skipped += 1
                continue
            pieces = [("", fallback)]
        embed_inputs = [f"{doc['title']}\n{ctx}\n{txt}" for ctx, txt in pieces]
        vecs = C.embed(embed_inputs)
        if len(vecs) != len(pieces):
            raise SystemExit(f"임베딩 개수가 맞지 않습니다: {f.name}")

        tbl.delete(f"doc_id = '{did}'")     # 넣다가 실패해도 다음 실행이 이 문서를 다시 넣는다
        rel = str(f.relative_to(target))
        tbl.add([{
            "doc_id": did, "path": str(f), "rel": rel, "title": doc["title"],
            "heading": ctx, "chunk_id": i, "text": txt,
            "date": doc["date"], "tags": doc["tags"], "doc_type": doc["doc_type"],
            "mtime": f.stat().st_mtime, "fhash": fh, "vector": v,
        } for i, ((ctx, txt), v) in enumerate(zip(pieces, vecs))])
        added += 1
        chunks_total += len(pieces)
        if n % 200 == 0:
            print(f"  [{n}/{len(files)}] added={added} skipped={skipped} chunks={chunks_total}")

    stale = set(existing_hashes(tbl)) - seen_ids
    for sid in stale:
        tbl.delete(f"doc_id = '{sid}'")

    tbl.create_index("text", config=FTS(), replace=True)

    print(f"done. added/updated={added}, skipped={skipped}, chunks={chunks_total}, "
          f"pruned={len(stale)}, failed={failed}")
    print(f"table rows now: {tbl.count_rows()}")
    if args.rebuild:
        if failed:      # 읽지 못한 노트가 있으면 기존 색인을 바꾸지 않는다
            shutil.rmtree(C.DB_DIR, ignore_errors=True)
            print("읽지 못한 노트가 있어 기존 색인을 그대로 둡니다. 고친 뒤 다시 --rebuild 하세요.", file=sys.stderr)
            return 1
        del tbl
        old_meta = C.load_meta()
        if old.exists():
            shutil.rmtree(old)      # 지난 사본을 못 지우면 멈춘다 (남겨 두지 않는다)
        swapping.touch()
        if live.exists():
            live.rename(old)
        try:
            C.DB_DIR.rename(live)
            C.save_meta(now)
        except BaseException:   # 바꾸다 실패하면 기존 색인과 설정으로 되돌린다
            if old.exists():
                shutil.rmtree(live, ignore_errors=True)
                old.rename(live)
                C.save_meta(old_meta)
            swapping.unlink(missing_ok=True)
            raise
        swapping.unlink(missing_ok=True)
        if old.exists():
            shutil.rmtree(old)      # 못 지우면 오류로 알린다. 지난 색인이 디스크에 남기 때문이다
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
