#!/usr/bin/env python3
"""블록 파일 구조 검사. 실패 시 exit 1."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude/skills/session-knowledge"
# 블록 파일: 소요 시간(분)
BLOCKS = {
    "block0-wall.md": 8,
    "block1-structure.md": 10,
    "block2-agent-search.md": 15,
    "block3-search-quality.md": 12,
    "block4-moc.md": 12,
    "block5-operate.md": 10,
    "block6-evaluate.md": 10,
    "block7-team.md": 15,
    "block8-vector.md": 30,
}
STOP_LINE = '실행이 끝나면 "완료" 또는 "다음"이라고 입력해주세요.'
HEADS = ("## EXPLAIN", "## EXECUTE", "## QUIZ")
# 절마다 있어야 하는 표시
REQUIRED = {"## EXPLAIN": ["🎙️"], "## EXECUTE": ["✅ **이렇게 되면 성공:**", STOP_LINE],
            "## QUIZ": ["**적용 문제"]}


def sections(text: str) -> tuple[list[str], dict[str, str]]:
    """코드 블록 밖의 ## 제목으로 절을 나눈다. (제목이 나온 순서, 절 본문)"""
    heads, out, cur, fenced = [], {}, "", False
    for line in text.splitlines():
        if re.match(r"\s*```", line):
            fenced = not fenced
        if not fenced and line.startswith("## "):
            cur = line.strip()
            heads.append(cur)
        out[cur] = out.get(cur, "") + line + "\n"
    return heads, out


def check_block(name: str, text: str) -> list[str]:
    errors, (heads, secs) = [], sections(text)
    if [h for h in heads if h in HEADS] != list(HEADS):
        return [f"{name}: 절이 EXPLAIN → EXECUTE → QUIZ 순서로 하나씩 있어야 함"]
    for head, marks in REQUIRED.items():
        errors += [f"{name}: {head} 절에 '{m}' 없음" for m in marks if m not in secs[head]]
    # 문항마다 정답 1개, 정답은 그 문항의 선택지 중 하나
    questions = re.split(r"(?=\*\*(?:적용 )?문제)", secs["## QUIZ"])[1:]
    if len(questions) != 2:
        errors.append(f"{name}: 퀴즈 {len(questions)}문항 (2문항이어야 함)")
    for i, q in enumerate(questions, 1):
        answers = re.findall(r"\*\*정답:\*\* ([A-Z])", q)
        options = re.findall(r"^\| ([A-Z]) \|", q, re.M)
        if options != ["A", "B", "C"] or len(answers) != 1 or answers[0] not in options:
            errors.append(f"{name}: {i}번 문항은 선택지 A·B·C와 정답 1개가 필요함 (선택지 {options}, 정답 {answers})")
    return errors


def main() -> int:
    errors = []
    router = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    progress = (SKILL / "templates/progress-template.md").read_text(encoding="utf-8")
    found = {p.name for p in (SKILL / "references").glob("*.md")}
    errors += [f"{n}: 파일 없음" for n in BLOCKS.keys() - found]
    errors += [f"{n}: 검사 목록에 없는 파일" for n in found - BLOCKS.keys()]
    for name, minutes in BLOCKS.items():
        num = re.match(r"block(\d+)", name)[1]
        if name in found:
            errors += check_block(name, (SKILL / "references" / name).read_text(encoding="utf-8"))
        if f"references/{name}" not in router:
            errors.append(f"SKILL.md: {name} 라우팅 없음")
        if f"~{minutes}" not in router:
            errors.append(f"SKILL.md: {name} 소요 시간 ~{minutes} 없음")
        if f"Block {num}:" not in progress:
            errors.append(f"progress-template.md: Block {num} 없음")
    for mark in ("STOP PROTOCOL", "**산출물 확인:**", STOP_LINE):
        if mark not in router:
            errors.append(f"SKILL.md: '{mark}' 없음")
    for label, minutes in {"~70분": 67}.items():
        if label not in readme or label not in router:
            errors.append(f"README·SKILL.md: '{label}' 표기 없음 (블록 합계 {minutes}분)")
    # 템플릿 참조가 실제 파일·폴더를 가리키는지
    docs = [ROOT / "README.md", *SKILL.rglob("*.md")]
    for ref in {r for p in docs for r in re.findall(r"templates/([\w./-]*\w)", p.read_text(encoding="utf-8"), re.A)}:
        if not (SKILL / "templates" / ref).exists():
            errors.append(f"templates/{ref}: 참조되지만 없음")
    print("\n".join(errors) if errors else f"OK: {len(BLOCKS)}블록 구조 통과")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
