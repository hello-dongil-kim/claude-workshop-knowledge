#!/usr/bin/env bash
# 한 방 갱신: 인덱스(증분+prune+키워드 색인) → [선택] 주제 지도.
#
#   bash refresh.sh            # 증분 인덱스
#   bash refresh.sh --moc      # 인덱스 + 주제 지도 재생성 (OpenAI 키 필요)
#
# 대상만 미리 보려면: index.py --dry-run
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HOME/.local/share/knowledge-search/.venv/bin/python"

case "$#:$*" in
  "0:") DO_MOC=0 ;;
  "1:--moc") DO_MOC=1 ;;
  *) echo "사용법: bash refresh.sh [--moc]" >&2; exit 2 ;;
esac
if [ ! -x "$PY" ]; then echo "venv 없음. 먼저: bash setup.sh" >&2; exit 1; fi

cd "$HERE"
echo "▶ 인덱스"
"$PY" index.py
if [ "$DO_MOC" = 1 ]; then
  echo "▶ 주제 지도"
  "$PY" moc.py --out "$("$PY" -c 'import common as C; print(C.VAULT)')/_moc_vector" --k 50 --llm
fi
echo "✓ refresh 완료"
