@echo off
chcp 65001 >nul
REM knowledge-search 1회 셋업 (Windows). venv와 DB는 Vault 밖(%USERPROFILE%\.local\share)에 둔다.
setlocal

REM common.py의 DATA_DIR(~/.local/share/knowledge-search)와 동일 경로 사용
set "DATA=%USERPROFILE%\.local\share\knowledge-search"
set "VENV=%DATA%\.venv"
if not exist "%DATA%" mkdir "%DATA%"

where uv >nul 2>nul
if errorlevel 1 (
  echo uv가 필요합니다. 설치: https://docs.astral.sh/uv/  ^(또는 "winget install astral-sh.uv"^)
  exit /b 1
)

REM --allow-existing: 다시 돌려도 멈추지 않는다
uv venv --python 3.13 --allow-existing "%VENV%" || exit /b 1
uv pip install --python "%VENV%\Scripts\python.exe" lancedb==0.42.1 openai==3.72.0 google-genai==3.11.1 tiktoken==0.14.0 python-frontmatter pyarrow==26.0.1 scikit-learn==1.10.0 || exit /b 1

echo ok. venv: %VENV%
echo 다음: OPENAI_API_KEY를 설정한 뒤  "%VENV%\Scripts\python.exe" index.py --dry-run
endlocal
