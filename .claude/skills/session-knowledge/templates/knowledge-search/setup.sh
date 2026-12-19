#!/usr/bin/env bash
# knowledge-search 1회 셋업. venv·DB는 Vault 밖(~/.local/share/knowledge-search)에 둔다.
set -euo pipefail

DATA="$HOME/.local/share/knowledge-search"
VENV="$DATA/.venv"
mkdir -p "$DATA"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv가 필요합니다. 설치: brew install uv  (또는 https://docs.astral.sh/uv/)" >&2
  exit 1
fi

uv venv --python 3.13 --allow-existing "$VENV"   # 다시 돌려도 멈추지 않는다
uv pip install --python "$VENV/bin/python" \
  lancedb==0.42.1 openai==3.72.0 google-genai==3.11.1 tiktoken==0.14.0 python-frontmatter pyarrow==26.0.1 scikit-learn==1.10.0

echo "ok. venv: $VENV"
echo "다음: OPENAI_API_KEY를 설정한 뒤  \"$VENV/bin/python\" index.py --dry-run"
