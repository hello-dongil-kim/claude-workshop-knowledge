"""knowledge-search: 설정·마크다운 청킹·임베딩·LanceDB 공용 모듈.

Vault 마크다운에 대한 쿼리타임 RAG 검색 레이어.
인덱스(venv·DB)는 Vault 밖에 둔다 — 클라우드 동기화 폴더의 바이너리 충돌·숨김파일 이슈 회피.

학습자 설정: 아래 VAULT 한 줄만 본인 경로로 바꾸면 된다 (또는 환경변수 KS_VAULT).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import fnmatch
import shutil
import sys
import tempfile
from pathlib import Path

import frontmatter
import lancedb
import pyarrow as pa
import tiktoken
from openai import OpenAI

# === 학습자 설정 ===========================================================
# 본인 Obsidian Vault(또는 검색 대상 폴더) 경로로 바꾸세요.
VAULT = Path(os.environ.get("KS_VAULT") or "~/Documents/MyVault").expanduser()
DEFAULT_TARGET = VAULT          # 하위 폴더만 인덱싱하려면 VAULT / "clippings" 등으로

# 색인하지 않을 폴더. 색인한 본문은 임베딩 공급자에게 전송되므로 민감 폴더를 여기에 더한다.
# 점(.)으로 시작하는 폴더(.obsidian·.trash·.claude 등)는 항상 제외한다.
EXCLUDE_DIRS = {"_private", "processed", "_moc", "_moc_vector"}
# ==========================================================================

# Windows 콘솔·파이프에서 한글과 기호가 깨지지 않게
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

# 인덱스 데이터는 Vault 밖(동기화 폴더 밖)에 — 충돌·숨김파일 이슈 회피
DATA_DIR = Path.home() / ".local/share/knowledge-search"
DB_DIR = DATA_DIR / "db"
TABLE = "chunks"
LEGACY_META = DATA_DIR / "meta.json"  # 예전 위치. 지금은 색인 폴더 안에 둔다(meta_path)

# 임베딩 공급자 (멀티 LLM) — 여기만 바꾸면 교체. 공급자 바꾸면 index.py --rebuild 필요.
EMBED_PROVIDER = "openai"          # "openai" | "gemini"
EMBED_MODEL = "text-embedding-3-large"   # openai. gemini면 자동으로 GEMINI_EMBED_MODEL 사용
GEMINI_EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 3072                   # openai 3-large = 3072, gemini-embedding-001 = 3072 (동일)
RERANK_MODEL = "gpt-6-luna"        # 재순위·주제명 LLM (OpenAI 키 필요). 모델 교체는 이 한 줄만

CHUNK_TOKENS = 500
CHUNK_OVERLAP = 80
EMBED_BATCH = 100

_enc = tiktoken.get_encoding("cl100k_base")
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")   # 네 칸 넘게 들여쓴 줄은 펜스가 아니다


def settings(target: Path) -> dict:
    """색인이 유효한 조건. 하나라도 바뀌면 벡터를 섞어 쓸 수 없다."""
    if EMBED_PROVIDER not in ("openai", "gemini"):
        raise SystemExit(f"EMBED_PROVIDER는 openai 또는 gemini만 지원합니다: {EMBED_PROVIDER!r}")
    model = GEMINI_EMBED_MODEL if EMBED_PROVIDER == "gemini" else EMBED_MODEL
    return {"target": str(target), "model": model, "dim": EMBED_DIM}


def load_meta() -> dict:
    p = meta_path() if meta_path().exists() else LEGACY_META
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def meta_path() -> Path:
    """이 색인을 만든 설정·대상 폴더. 색인 폴더 안에 있어, 폴더를 바꾸거나 지우면 설정도 함께 간다."""
    return DB_DIR / "meta.json"


def write_whole(path: Path, text: str) -> None:
    """새 임시 파일에 다 쓴 뒤 통째로 바꾼다. 쓰다 멈춰도 기존 파일이 남고, 링크를 따라가 덮어쓰지 않는다."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if path.exists():
            shutil.copymode(path, tmp)      # 임시 파일은 소유자 전용으로 생긴다 → 기존 파일의 권한을 잇는다
        else:
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(tmp, 0o666 & ~umask)   # 새 파일은 평소 만들 때와 같은 권한
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)                  # 실패하면 임시 파일을 남기지 않는다
        except OSError:
            pass                            # 정리 실패가 원래 오류를 가리지 않게 한다
        raise


def save_meta(meta: dict) -> None:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    write_whole(meta_path(), json.dumps(meta, ensure_ascii=False, indent=2))
    LEGACY_META.unlink(missing_ok=True)


def open_index():
    """검색·지도용. 색인이 없거나 만든 모델이 지금 설정과 다르면 멈춘다."""
    d = db()
    if TABLE not in d.list_tables().tables:
        raise SystemExit("색인이 없습니다. 먼저 index.py를 실행하세요.")
    meta = load_meta()
    if meta != settings(Path(meta.get("target", ""))):
        raise SystemExit("색인을 만든 설정이 지금과 다릅니다. index.py --rebuild 로 다시 만드세요.")
    vault = VAULT.resolve()
    if not Path(meta["target"]).is_relative_to(vault):
        raise SystemExit(f"이 색인은 다른 폴더의 것입니다: {meta['target']}\n"
                         f"지금 VAULT({vault})로 쓰려면 index.py --dry-run 으로 목록을 확인한 뒤 --rebuild 하세요.")
    if meta["target"] != str(vault):
        print(f"색인 대상: {meta['target']} (설정한 VAULT와 다름)", file=sys.stderr)
    return d.open_table(TABLE)


def excluded(name: str) -> bool:
    # 대소문자를 가리지 않는 파일 시스템에서 _Private 로 적어도 같은 폴더가 열린다
    return name.startswith(".") or name.casefold() in {d.casefold() for d in EXCLUDE_DIRS}


def md_files(target: Path) -> list[Path]:
    """색인 대상 .md. 숨김·제외 폴더와 심볼릭 링크는 뺀다. target은 resolve()한 경로."""
    vault = VAULT.resolve()
    if not target.is_relative_to(vault):
        raise SystemExit(f"색인 대상이 VAULT 밖입니다: {target}\n"
                         "다른 폴더를 색인하려면 KS_VAULT를 그 폴더로 지정하세요.")
    # VAULT 자체가 숨김·제외 폴더 아래에 있는 경우까지 막는다 (전체 경로의 폴더 이름을 본다)
    if any(excluded(p) for p in target.parts[1:]):
        raise SystemExit(f"제외 폴더는 색인할 수 없습니다: {target}")
    def stop(e: OSError):   # 열지 못한 폴더를 건너뛰면 빠진 색인이 멀쩡한 색인을 대신한다
        raise SystemExit(f"폴더를 열 수 없어 멈춥니다: {e.filename} ({e.strerror})")

    found = []
    for root, dirs, names in os.walk(target, onerror=stop):     # 링크된 폴더로는 들어가지 않는다
        dirs[:] = [d for d in dirs if not excluded(d)]
        for name in names:
            f = Path(root) / name
            if fnmatch.fnmatch(name, "*.md") and not excluded(name) and f.is_file() and f.resolve() == f:
                found.append(f)     # 링크를 거치면 실제 경로가 달라진다
    return sorted(found)


def sql_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def client() -> OpenAI:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("OPENAI_API_KEY 환경변수가 없습니다. 키를 설정한 뒤 다시 실행하세요.")
    return OpenAI(api_key=key)


def db():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    return lancedb.connect(str(DB_DIR))


def schema() -> pa.Schema:
    return pa.schema([
        pa.field("doc_id", pa.string()),
        pa.field("path", pa.string()),
        pa.field("rel", pa.string()),
        pa.field("title", pa.string()),
        pa.field("heading", pa.string()),
        pa.field("chunk_id", pa.int32()),
        pa.field("text", pa.string()),
        pa.field("date", pa.string()),
        pa.field("tags", pa.string()),
        pa.field("doc_type", pa.string()),
        pa.field("mtime", pa.float64()),
        pa.field("fhash", pa.string()),
        pa.field("vector", pa.list_(pa.float32(), EMBED_DIM)),
    ])


def open_table(overwrite: bool = False):
    d = db()
    if overwrite:
        return d.create_table(TABLE, schema=schema(), mode="overwrite")
    if TABLE in d.list_tables().tables:        # lancedb는 ListTablesResponse 반환 → .tables
        return d.open_table(TABLE)
    return d.create_table(TABLE, schema=schema())


def doc_id(path: str) -> str:
    return hashlib.sha1(path.encode("utf-8")).hexdigest()


def file_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def read_doc(p: Path) -> dict:
    raw = p.read_text(encoding="utf-8", errors="replace")
    title, date, tags, dtype, content = p.stem, "", "", "", raw
    try:
        post = frontmatter.loads(raw)
        title = str(post.get("title") or p.stem)
        date = str(post.get("date") or post.get("created") or "")
        dtype = str(post.get("type") or "")
        t = post.get("tags") or []
        tags = " ".join(str(x) for x in t) if isinstance(t, list) else str(t)
        content = post.content
    except Exception as e:
        print(f"  ! frontmatter 해석 실패 {p.name}: {e}", file=sys.stderr)
    return {"title": title, "date": date, "tags": tags,
            "doc_type": dtype, "content": content, "raw": raw}


def _md_sections(content: str) -> list[tuple[str, str]]:
    out, buf, stack, cur, fence = [], [], [], "", ""
    for ln in content.split("\n"):
        f = FENCE_RE.match(ln)
        if f and not fence:
            if not (f.group(1)[0] == "`" and "`" in ln[f.end():]):   # ```a`b 는 펜스가 아니다
                fence = f.group(1)
        elif f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence) and ln.strip(" \t") == f.group(1):
            fence = ""          # 같은 문자, 같거나 더 긴 펜스만 블록을 닫는다
        m = None if fence else HEAD_RE.match(ln)   # 코드 블록 안의 # 은 제목이 아니다
        if m:
            if "\n".join(buf).strip():
                out.append((cur, "\n".join(buf).strip()))
            buf = []
            level, htitle = len(m.group(1)), m.group(2).strip()
            stack = [s for s in stack if s[0] < level]
            stack.append((level, htitle))
            cur = " > ".join(t for _, t in stack)
        else:
            buf.append(ln)
    if "\n".join(buf).strip():
        out.append((cur, "\n".join(buf).strip()))
    return out or [("", content.strip())]


def md_chunk(content: str) -> list[tuple[str, str]]:
    """마크다운 헤딩 단위로 나누고, 긴 섹션만 토큰 윈도우로 분할. (heading, text) 리스트."""
    out, step = [], CHUNK_TOKENS - CHUNK_OVERLAP
    for ctx, sec in _md_sections(content):
        if not sec:
            continue
        toks = _enc.encode(sec, disallowed_special=())   # <|endoftext|> 같은 글자도 본문으로
        if len(toks) <= CHUNK_TOKENS:
            out.append((ctx, sec))
            continue
        for i in range(0, len(toks), step):
            out.append((ctx, _enc.decode(toks[i:i + CHUNK_TOKENS])))
            if i + CHUNK_TOKENS >= len(toks):
                break
    return out


def _embed_openai(texts: list[str]) -> list[list[float]]:
    cl = client()
    vecs: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH):
        resp = cl.embeddings.create(model=EMBED_MODEL, input=texts[i:i + EMBED_BATCH])
        vecs.extend(d.embedding for d in resp.data)
    return vecs


def _embed_gemini(texts: list[str]) -> list[list[float]]:
    # pip install google-genai ; GEMINI_API_KEY 필요
    from google import genai
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY 환경변수가 없습니다.")
    g = genai.Client(api_key=key)
    vecs: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH):
        r = g.models.embed_content(
            model=GEMINI_EMBED_MODEL, contents=texts[i:i + EMBED_BATCH],
            config={"output_dimensionality": EMBED_DIM},
        )
        vecs.extend(e.values for e in r.embeddings)
    return vecs


def embed(texts: list[str]) -> list[list[float]]:
    if EMBED_PROVIDER == "gemini":
        return _embed_gemini(texts)
    return _embed_openai(texts)


def llm_rerank(query: str, cands: list[dict], k: int) -> list[dict]:
    cl = client()
    listing = "\n".join(f"[{i}] {c['title']} :: {c['snippet'][:160]}" for i, c in enumerate(cands))
    prompt = (
        f"질문: {query}\n\n다음 후보를 질문과의 관련도 순으로 재정렬하라. "
        f"가장 관련 높은 순으로 인덱스 번호만 쉼표로 출력(상위 {k}개). 예: 3,0,5\n\n{listing}"
    )
    try:
        r = cl.chat.completions.create(model=RERANK_MODEL,
                                       messages=[{"role": "user", "content": prompt}])
        order = [int(x) for x in re.findall(r"\d+", r.choices[0].message.content)]
        seen, ranked = set(), []
        for idx in order:
            if 0 <= idx < len(cands) and idx not in seen:
                seen.add(idx); ranked.append(cands[idx])
        for i, c in enumerate(cands):
            if i not in seen:
                ranked.append(c)
        return ranked[:k]
    except Exception as e:
        print(f"  ! 재순위 실패, 원래 순위를 씁니다: {e}", file=sys.stderr)
        return cands[:k]
