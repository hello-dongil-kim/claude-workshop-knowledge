"""증분 인덱서.

    python index.py                 # VAULT(common.py) 인덱싱
    python index.py --target DIR    # 다른 폴더(재귀 *.md)
    python index.py --dry-run       # 대상 파일 목록·토큰 수만 출력 (API 호출 없음)
    python index.py --rebuild       # 전체 재구축 (대상 폴더·모델을 바꿨을 때)

색인 하나는 대상 폴더 하나를 담는다. 대상이나 모델을 바꾸면 --rebuild가 필요하다.
증분: 내용 해시가 같은 파일은 건너뜀. prune: 삭제·이름변경·제외된 파일의 벡터를 제거.
 끝에 FTS(BM25) 인덱스 생성 → 하이브리드 검색.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lancedb.index import FTS

import common as C


def existing_hashes(tbl) -> dict[str, str]:
    rows = tbl.search().select(["doc_id", "fhash"]).limit(10_000_000).to_list()
    return {r["doc_id"]: r["fhash"] for r in rows}


def main() -> int:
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

    if not args.rebuild and C.TABLE in C.db().list_tables().tables and meta != now:
        print(f"기존 색인과 설정이 다릅니다.\n  기존: {meta}\n  지금: {now}\n"
              "바꾸려면 --rebuild 를 붙이세요(전체를 다시 임베딩합니다).", file=sys.stderr)
        return 2
    if files:
        C.embed(["연결 확인"])  # 키·네트워크 문제를 기존 색인을 지우기 전에 드러낸다

    tbl = C.open_table(overwrite=True) if args.rebuild else C.open_table()
    if args.rebuild:
        print("rebuilt table (overwrite)")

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

        tbl.delete(f"doc_id = '{did}'")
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
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
