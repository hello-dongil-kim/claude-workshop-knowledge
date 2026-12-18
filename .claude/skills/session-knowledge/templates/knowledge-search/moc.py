"""주제 MOC(Map of Content) 자동 생성.

인덱스 임베딩을 재활용해 문서를 주제 클러스터링(KMeans) → 주제별 MOC 마크다운 생성.
평면 더미 위에 '항해 가능한 지도'를 얹는다(②정보계층 = 지식그래프).

    python moc.py --out ~/Documents/MyVault/_moc_vector                # 키워드 라벨
    python moc.py --out ~/Documents/MyVault/_moc_vector --k 50 --llm   # LLM 주제명 (OpenAI 키 필요)

--out은 이 스크립트 전용 폴더다. 다시 돌리면 지난번에 만든 파일을 지우고 새로 쓴다.
손으로 만든 지도(_moc/)와 섞지 않는다.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans

import common as C

STOP = set("""
그리고 그러나 하지만 또한 그런 이런 저런 위한 통해 대한 관련 위해 더 안 못 수 것 등 및 의 가 이 그 저
the a an of for to in on and or with how why what is are be by from your you we it this that
""".split())
DATE_RE = re.compile(r"^\d{6,8}$")
NUM_RE = re.compile(r"^\d+$")
MARK = "knowledge-search"     # frontmatter의 generated_by가 이 값인 파일만 다시 쓰거나 지운다
TOKEN_SPLIT = re.compile(r"[ _\-/\(\)\[\]·,.~!?…“”\"'’]+")


def label(titles: list[str], n: int = 3) -> str:
    cnt: Counter = Counter()
    for t in titles:
        for tok in TOKEN_SPLIT.split(t):
            tok = tok.strip()
            if len(tok) < 2 or tok in STOP or DATE_RE.match(tok) or NUM_RE.match(tok):
                continue
            cnt[tok] += 1
    top = [w for w, _ in cnt.most_common(n)]
    return "_".join(top) if top else "기타"


def llm_label(titles: list[str]) -> str:
    cl = C.client()
    prompt = ("다음은 한 주제 클러스터로 묶인 글 제목들이다. 이를 아우르는 간결한 한국어 "
              "주제명을 2~5어절로 하나만 출력하라. 매체명·날짜·기자명 제외, 설명 없이 주제명만.\n\n"
              + "\n".join(f"- {t}" for t in titles[:25]))
    try:
        r = cl.chat.completions.create(model=C.RERANK_MODEL,
                                       messages=[{"role": "user", "content": prompt}])
        return r.choices[0].message.content.strip().strip('"').strip("'").replace("\n", " ").strip()
    except Exception as e:
        print(f"  ! 주제명 생성 실패, 키워드로 대신합니다: {e}")
        return label(titles)


def slug(name: str) -> str:
    s = re.sub(r"[ /\\:|]+", "_", name.strip())
    return re.sub(r"[^\w가-힣_]", "", s) or "기타"


def is_mine(p: Path) -> bool:
    try:        # 링크는 가리키는 파일이 생성물이어도 직접 만든 것으로 본다
        return not p.is_symlink() and C.frontmatter.load(str(p)).get("generated_by") == MARK
    except Exception:
        return False


def link_path(path: str, rel: str) -> str:
    """위키링크는 Vault 기준 경로로 건다. 하위 폴더만 색인했어도 링크가 맞게."""
    p, vault = Path(path), C.VAULT.resolve()
    p = p.relative_to(vault) if p.is_relative_to(vault) else Path(rel)
    return p.with_suffix("").as_posix()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=50)
    ap.add_argument("--llm", action="store_true")
    args = ap.parse_args()

    tbl = C.open_index()
    rows = tbl.search().select(["doc_id", "path", "rel", "title", "vector"]).limit(10_000_000).to_list()

    vecs: dict[str, list] = defaultdict(list)
    meta: dict[str, tuple[str, str]] = {}
    for r in rows:
        if not Path(r["path"]).is_file():       # 옮기거나 지운 노트는 다음 갱신 전에도 지도에 넣지 않는다
            continue
        vecs[r["doc_id"]].append(r["vector"])
        meta[r["doc_id"]] = (r["title"], link_path(r["path"], r["rel"]))
    ids = list(vecs)
    if len(ids) < 2:
        print("문서가 2개 이상 있어야 주제를 나눌 수 있습니다.")
        return 2
    args.k = max(1, args.k) if len(ids) >= args.k else max(2, len(ids) // 2)
    X = np.array([np.mean(vecs[i], axis=0) for i in ids], dtype=np.float32)
    X /= (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    print(f"docs={len(ids)} dim={X.shape[1]} k={args.k}")

    km = KMeans(n_clusters=args.k, random_state=42, n_init=10).fit(X)
    clusters: dict[int, list[str]] = defaultdict(list)
    for did, lab in zip(ids, km.labels_):
        clusters[int(lab)].append(did)

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    old = [p for p in out.iterdir() if p.suffix.lower() == ".md"]     # _index.MD 도 본다
    if not all(is_mine(p) for p in old):
        print(f"{out}에 직접 만든 파일이 있습니다. 빈 폴더나 전용 폴더를 --out으로 지정하세요.")
        return 2
    idx = ["---", "title: 지식 지도 (MOC 인덱스)", "type: docs", "tags: [MOC]",
           f"generated_by: {MARK}", "---", "", f"# 주제 지도 ({args.k}개 토픽)", ""]

    named = []
    for cid, members in clusters.items():
        name = llm_label([meta[m][0] for m in members]) if args.llm else label([meta[m][0] for m in members])
        named.append((name, members))
    named.sort(key=lambda x: -len(x[1]))

    pages: dict[str, str] = {}
    seen: Counter = Counter()
    for rank, (name, members) in enumerate(named, 1):
        base = slug(name); seen[base] += 1
        if seen[base] > 1:
            base = f"{base}_{seen[base]}"
        slug_name = f"{rank:02d}_{base}"
        lines = ["---", f"title: {json.dumps(f'MOC — {name}', ensure_ascii=False)}", "type: docs",
                 "tags: [MOC]", f"generated_by: {MARK}", "---", "",
                 f"# MOC — {name}  ({len(members)}건)", ""]
        for title, link in sorted((meta[m] for m in members), key=lambda x: x[0]):
            # 같은 이름의 노트가 여러 폴더에 있을 수 있어 경로로 건다
            shown = re.sub(r"[\[\]|]", " ", title)
            lines.append(f"- [[{link}|{shown}]]")
        pages[f"{slug_name}.md"] = "\n".join(lines) + "\n"
        idx.append(f"- [[{slug_name}|{name}]] — {len(members)}건")

    pages["_index.md"] = "\n".join(idx) + "\n"

    for fname, text in pages.items():
        dst = out / fname
        C.write_whole(dst, text)
    for p in old:       # 주제명이 바뀌면 파일명도 바뀐다 → 새 파일을 다 쓴 뒤에 남은 지난 생성물을 치운다
        if p.exists() and not any(p.samefile(out / n) for n in pages):
            p.unlink()
    print(f"wrote {len(named)} MOCs + _index.md to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
