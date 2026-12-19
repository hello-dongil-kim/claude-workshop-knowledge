#!/usr/bin/env python3
"""knowledge-search 시험. 임베딩을 가짜로 바꿔 키·네트워크·과금 없이 돈다.

setup.sh로 만든 venv의 파이썬으로 실행한다(색인은 임시 폴더에 만들므로 내 색인은 그대로다):
    "$HOME/.local/share/knowledge-search/.venv/bin/python" scripts/test_knowledge_search.py
다른 위치의 코드를 시험하려면 폴더를 인자로 준다.
"""
import contextlib
import hashlib
import io
import json
import os
import random
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODE = Path(sys.argv[1] if len(sys.argv) > 1 else
            ROOT / ".claude/skills/session-knowledge/templates/knowledge-search").resolve()
TMP = Path(tempfile.mkdtemp()).resolve()
VAULT = TMP / "vault"
os.environ.update(HOME=str(TMP), USERPROFILE=str(TMP), KS_VAULT=str(VAULT))
for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
    os.environ.pop(key, None)
sys.dont_write_bytecode = True
sys.path.insert(0, str(CODE))
import common as C  # noqa: E402

assert C.DATA_DIR.is_relative_to(TMP), "실제 색인을 건드리면 안 된다"
sent: list[str] = []


def fake_embed(texts):
    sent.extend(texts)
    rnd = [random.Random(hashlib.sha1(t.encode()).hexdigest()) for t in texts]
    return [[r.random() for _ in range(C.EMBED_DIM)] for r in rnd]


C.embed = fake_embed


def run(script, *args):
    """스크립트를 실행해 (종료 코드, 출력)을 돌려준다."""
    out, old = io.StringIO(), sys.argv
    sys.argv = [script, *map(str, args)]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            runpy.run_path(str(CODE / script), run_name="__main__")
    except SystemExit as e:
        if isinstance(e.code, str):
            return 1, out.getvalue() + e.code
        return e.code or 0, out.getvalue()
    finally:
        sys.argv = old
    return 0, out.getvalue()


def rels():
    return {r["rel"] for r in C.db().open_table(C.TABLE).search().limit(1000).to_list()}


def note(path, body, **meta):
    p = TMP / path
    p.parent.mkdir(parents=True, exist_ok=True)
    head = "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in meta.items())
    p.write_text(f"---\n{head}---\n{body}\n", encoding="utf-8")
    return p


def hits(*args):
    code, out = run("search.py", "질문", "--json", *args)
    assert code == 0, out
    return {h["rel"] for h in json.loads(out[out.index("["):])}


def test_private_notes_are_never_sent():
    code, out = run("index.py", "--dry-run")
    assert code == 0 and "a.md" in out and not sent, "dry-run은 아무것도 보내지 않는다"
    assert run("index.py")[0] == 0
    assert rels() == {"a.md", "b.md", "sub/a.md"}, rels()
    assert "비밀" not in "".join(sent)


def test_links_and_excluded_target():
    assert run("index.py", "--dry-run", "--target", VAULT / "_private")[0] != 0
    (VAULT / "_private/sub").mkdir(exist_ok=True)
    assert run("index.py", "--dry-run", "--target", VAULT / "_private/sub")[0] == 1
    assert C.excluded("_Private") and C.excluded("_MOC"), "대소문자만 바꾼 이름도 제외한다"
    outside = note("_private/notes/x.md", "Vault 밖 제외 폴더의 비밀").parent
    assert run("index.py", "--dry-run", "--target", outside)[0] != 0, "VAULT 밖은 대상이 아니다"
    hidden = note(".trash/notes/y.md", "숨김 폴더 아래의 노트").parent
    vault = C.VAULT
    try:
        for root in (outside, hidden):      # KS_VAULT를 제외·숨김 폴더 아래로 잡은 경우
            C.VAULT = root
            assert run("index.py", "--dry-run", "--target", root)[0] != 0, root
    finally:
        C.VAULT = vault
    if (VAULT / "inner.md").is_symlink():
        assert not {"link.md", "inner.md", "linkdir/x.md"} & rels()


def test_special_token_text():
    assert C.md_chunk("본문 <|endoftext|> 끝")[0][1] == "본문 <|endoftext|> 끝"


def test_filters():
    assert hits("--tag", "브랜드") == {"a.md"}, "브랜드전략까지 잡으면 안 된다"
    assert hits("--tag", "it's") == {"b.md"}
    assert hits("--since", "2025-06") == {"a.md"}
    moved = (VAULT / "b.md").rename(TMP / "b.moved")        # 색인한 뒤 Vault 밖으로 옮긴 노트
    try:
        assert "b.md" not in hits(), "옮긴 노트는 다음 갱신 전에도 결과에 나오지 않는다"
    finally:
        moved.rename(VAULT / "b.md")


def test_other_target_or_model_needs_rebuild():
    assert run("index.py", "--target", TMP / "vault-old")[0] != 0, "VAULT 밖은 대상이 아니다"
    model, C.EMBED_MODEL = C.EMBED_MODEL, "other-model"
    try:
        assert run("index.py")[0] == 2
        assert run("search.py", "질문")[0] != 0
    finally:
        C.EMBED_MODEL = model
    meta = C.meta_path().read_text(encoding="utf-8")
    C.meta_path().unlink()                     # 이전 버전이 만든, 설정 기록이 없는 색인
    assert run("index.py")[0] == 2
    C.meta_path().write_text(meta, encoding="utf-8")


def test_search_refuses_index_of_another_vault():
    vault, C.VAULT = C.VAULT, TMP / "vault-old"
    sent.clear()
    try:
        assert run("search.py", "질문")[0] != 0 and not sent
    finally:
        C.VAULT = vault


def test_prune_and_read_failure():
    read_doc = C.read_doc

    def flaky(p):
        if p.name == "b.md":
            raise OSError("일시 오류")
        return read_doc(p)

    C.read_doc = flaky
    try:
        assert run("index.py")[0] == 1
    finally:
        C.read_doc = read_doc
    assert "b.md" in rels(), "읽기 실패로 색인을 지우면 안 된다"
    (VAULT / "sub/a.md").unlink()
    assert run("index.py")[0] == 0
    assert rels() == {"a.md", "b.md"}


def test_rebuild_failure_keeps_old_index():
    before, meta, embed = rels(), C.load_meta(), C.embed

    def broken(texts):
        if texts == ["연결 확인"]:
            return embed(texts)
        raise RuntimeError("임베딩 실패")

    C.embed = broken
    try:
        try:
            code = run("index.py", "--rebuild")[0]
        except RuntimeError:
            code = 1
    finally:
        C.embed = embed
    assert code != 0
    assert rels() == before and C.load_meta() == meta, "재구축이 실패하면 기존 색인이 남아야 한다"
    read_doc = C.read_doc
    C.read_doc = lambda p: (_ for _ in ()).throw(OSError("일시 오류")) if p.name == "b.md" else read_doc(p)
    try:
        assert run("index.py", "--rebuild")[0] == 1
    finally:
        C.read_doc = read_doc
    assert rels() == before and C.load_meta() == meta, "읽지 못한 노트가 있으면 바꾸지 않는다"
    assert run("index.py", "--rebuild")[0] == 0 and rels() == before
    old, new = C.DB_DIR.with_name("db.old"), C.DB_DIR.with_name("db.new")
    assert not old.exists() and not new.exists()
    assert C.meta_path().is_relative_to(C.DB_DIR), "설정은 색인 폴더와 함께 바뀌고 함께 지워진다"
    C.DB_DIR.rename(old)        # 바꾸는 도중에 멈췄거나, 색인을 일부러 지웠는데 지난 사본이 남은 상태
    sent.clear()
    for _ in range(2):          # 몇 번을 돌려도 멈춘다 (한 번 멈추고 다음에 전체를 보내면 안 된다)
        assert run("index.py")[0] == 2 and not sent, "색인이 없어졌으면 평소 갱신은 보내지 않고 멈춘다"
    C.embed = broken            # 복구용 재구축이 실패해도 계속 멈춘다
    try:
        with contextlib.suppress(RuntimeError):
            run("index.py", "--rebuild")
    finally:
        C.embed = embed
    sent.clear()
    assert old.exists() and run("index.py")[0] == 2 and not sent, "재구축이 실패한 뒤에도 평소 갱신은 보내지 않는다"
    assert run("index.py", "--rebuild")[0] == 0 and rels() == before and not old.exists()
    assert any("브랜드 메모" in s for s in sent), "지난 사본을 되살리지 않고 원본으로 다시 만든다"
    C.LEGACY_META.write_text("{}", encoding="utf-8")     # 예전 위치의 설정은 새 색인이 자리 잡은 뒤에만 지운다
    assert run("index.py")[0] == 0 and not C.LEGACY_META.exists()


def test_unreadable_folder_stops_instead_of_shrinking():
    if os.name == "nt" or os.geteuid() == 0:
        return
    locked = note("vault/locked/z.md", "잠긴 폴더의 노트").parent
    before = rels()
    locked.chmod(0)
    try:
        assert run("index.py", "--rebuild")[0] != 0, "열지 못한 폴더가 있으면 멈춘다"
    finally:
        locked.chmod(0o755)
        (locked / "z.md").unlink()
        locked.rmdir()
    assert rels() == before


def test_fence_longer_than_inner():
    body = "# 밖\n\n````md\n```\n# 안\n```\n````\n\n## 다음\n본문"
    heads = [h for h, _ in C._md_sections(body)]
    assert heads == ["밖", "밖 > 다음"], heads
    nbsp = "# A\n```\n```\u00a0\n# 아직 코드\n```\n## B\n본문"      # 닫는 줄 뒤에는 공백과 탭만 온다
    assert [h for h, _ in C._md_sections(nbsp)] == ["A", "A > B"]
    indented = "# A\n\n    ```\n    코드 블록 안의 백틱 줄\n\n## B\n본문"
    assert [h for h, _ in C._md_sections(indented)] == ["A", "A > B"]


def test_moc_rewrites_only_its_own_files():
    out = VAULT / "_moc_vector"
    for _ in range(2):
        assert run("moc.py", "--out", out, "--k", 2)[0] == 0
        assert len(list(out.glob("*.md"))) == 3, "주제 2개 + _index.md"
    mine = note("vault/_moc/_index.md", "손으로 만든 지도")
    before = mine.read_text(encoding="utf-8")
    assert run("moc.py", "--out", mine.parent)[0] == 2
    assert mine.read_text(encoding="utf-8") == before
    link = out / "manual.md"                # 생성물을 가리키는, 직접 만든 링크
    with contextlib.suppress(OSError):
        link.symlink_to(out / "_index.md")
        assert run("moc.py", "--out", out, "--k", 2)[0] == 2 and link.is_symlink(), "직접 만든 링크를 지우지 않는다"
        link.unlink()
    caps = TMP / "caps/_INDEX.MD"           # 대소문자를 가리지 않는 파일 시스템에서는 _index.md와 같은 파일이다
    caps.parent.mkdir()
    caps.write_text("손으로 만든 지도\n", encoding="utf-8")
    assert run("moc.py", "--out", caps.parent, "--k", 2)[0] == 2 and len(list(caps.parent.iterdir())) == 1
    assert caps.read_text(encoding="utf-8") == "손으로 만든 지도\n", "직접 만든 파일은 덮어쓰지 않는다"
    run("index.py")
    assert rels() == {"a.md", "b.md"}, "지도는 색인하지 않는다"


def test_moc_keeps_note_that_mentions_mark():
    p = note("out/mine.md", "generated_by: knowledge-search 라는 표시를 설명하는 노트")
    assert run("moc.py", "--out", p.parent, "--k", 2)[0] == 2
    assert p.exists() and len(list(p.parent.iterdir())) == 1


def test_subfolder_index_links_from_vault_and_prunes_to_zero():
    notes = [note(f"vault/res/{n}.md", n) for n in ("c", "d")]
    assert run("index.py", "--rebuild", "--target", VAULT / "res")[0] == 0
    assert "색인 대상:" in run("search.py", "질문")[1]
    assert run("moc.py", "--out", TMP / "moc2", "--k", 2)[0] == 0
    assert "[[res/c|c]]" in "".join(p.read_text(encoding="utf-8") for p in (TMP / "moc2").glob("*.md"))
    C.db().drop_table(C.TABLE)              # 색인 표만 사라지고 설정(대상: res)은 남은 상태
    sent.clear()
    assert run("index.py")[0] == 2 and not sent, "남은 설정과 대상이 다르면 넓혀서 보내지 않는다"
    assert run("index.py", "--rebuild", "--target", VAULT / "res")[0] == 0
    only = note("vault/res/t.md", "", title="제목만", tags=["꼬리표"])
    out = run("index.py", "--dry-run", "--target", VAULT / "res")[1]
    assert "약 0토큰" not in out and "태그" in out, "미리 보기는 실제로 보내는 글을 센다"
    only.unlink()
    for p in notes:
        p.unlink()
    sent.clear()
    assert run("index.py", "--target", VAULT / "res")[0] == 0
    assert rels() == set() and not sent, "0건이면 보내지 않고 정리만 한다"


def test_heading_inside_code_fence():
    assert [h for h, _ in C._md_sections("# A\n```\n# no\n```\nx\n## B\ny")] == ["A", "A > B"]


def test_refresh_rejects_unknown_option():
    if os.name == "nt":
        return
    py = C.DATA_DIR / ".venv/bin/python"
    py.parent.mkdir(parents=True, exist_ok=True)
    py.write_text("#!/bin/sh\nexit 3\n")        # 실패하는 가짜 파이썬
    py.chmod(0o755)
    env = {**os.environ, "OPENAI_API_KEY": "fake"}
    for args in (["--dry-run"], ["--moc", "--dry-run"], []):
        r = subprocess.run(["bash", str(CODE / "refresh.sh"), *args],
                           capture_output=True, text=True, env=env)
        assert r.returncode == (2 if args else 3) and "완료" not in r.stdout, r.stdout


def test_rebuild_refuses_index_without_settings():
    assert run("index.py", "--rebuild")[0] == 0
    before, meta = rels(), C.meta_path().read_text(encoding="utf-8")
    C.meta_path().unlink()      # 다른 도구가 같은 폴더에 만든 색인에는 설정 기록이 없다
    sent.clear()
    try:
        assert run("index.py", "--rebuild")[0] == 2 and not sent and rels() == before, "남의 색인을 지우지 않는다"
    finally:
        C.meta_path().write_text(meta, encoding="utf-8")


note("vault/a.md", "# 전략\n브랜드 메모", title="It's [브랜드]", date="2026-01-02", tags=["브랜드"])
note("vault/b.md", "김치찌개", title="요리", created="2025-05-01", tags=["브랜드전략", "it's"])
note("vault/sub/a.md", "같은 이름")
note("vault-old/c.md", "옛 볼트")
for hidden in ("vault/.trash/x.md", "vault/_private/x.md", "outside/x.md"):
    note(hidden, "비밀")
with contextlib.suppress(OSError):              # Windows는 링크 권한이 없을 수 있다
    (VAULT / "link.md").symlink_to(TMP / "outside/x.md")
    (VAULT / "linkdir").symlink_to(TMP / "outside")
    (VAULT / "inner.md").symlink_to(VAULT / "_private/x.md")

failed = 0
for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
    try:
        fn()
        print(f"ok   {name}")
    except Exception as e:  # noqa: BLE001 - 하나가 깨져도 나머지를 본다
        failed += 1
        print(f"FAIL {name}: {type(e).__name__} {re.sub(chr(10), ' ', str(e))[:150]}")
sys.exit(1 if failed else 0)
