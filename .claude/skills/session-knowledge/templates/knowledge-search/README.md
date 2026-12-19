# knowledge-search (워크샵 템플릿 — 심화 B8 전용)

Vault 마크다운에 대한 **벡터 RAG** 검색 엔진. `session-knowledge`의 **심화 트랙(B8)** 산출물이다.
기본 트랙(B0~B5, 에이전트 검색)은 이 코드가 필요 없다 — 노트가 수천+이고 빠른 시맨틱 검색이 필요할 때만 쓴다.

> **색인하면 노트 본문이 임베딩 공급자(OpenAI 또는 Gemini)에게 전송된다.** 보내도 되는 폴더만 대상으로 정하고, `--dry-run`으로 목록을 먼저 확인한다.

## 구성

| 파일 | 역할 |
|------|------|
| `common.py` | 설정(대상 폴더·제외 폴더·공급자·모델)·청킹·임베딩·재순위 |
| `index.py` | 증분 인덱서. `--dry-run`(목록·토큰 수만) · `--rebuild`(전체 다시) |
| `search.py` | 하이브리드 검색 (벡터+키워드 RRF · 필터 · `--rerank`) |
| `moc.py` | 주제 지도 자동 생성 (KMeans + 선택: LLM 주제명). 전용 폴더에만 쓴다 |
| `setup.sh` / `setup.bat` | venv 1회 셋업 (Vault 밖) |
| `refresh.sh` | 한 방 갱신 (index → `--moc`면 주제 지도까지. 주제명은 내 컴퓨터에서 만들고 LLM으로 보내지 않는다). macOS·Linux 전용이다. Windows는 `index.py`와 `moc.py`를 차례로 실행한다 |

## 빠른 시작

이 폴더를 내 컴퓨터의 작업 위치로 복사한 뒤, **복사한 폴더 안에서** 실행한다. 키는 명령에 직접 적지 않고 숨김 입력으로 넣는다(명령 기록에 남지 않는다). 키는 입력한 그 터미널 창에서만 유효하다.

macOS (터미널, zsh):

```bash
export KS_VAULT="$HOME/Documents/MyVault"   # 보내도 되는 폴더
read -rs "OPENAI_API_KEY?키 입력: " && export OPENAI_API_KEY
bash setup.sh
PY="$HOME/.local/share/knowledge-search/.venv/bin/python"
"$PY" index.py --dry-run      # 전송될 파일 목록·토큰 수 확인 (아무것도 보내지 않는다)
```

**여기서 멈추고 목록을 확인한다.** 보내면 안 되는 노트가 있으면 먼저 뺀다. 목록과 예상 비용에 동의할 때만 다음을 실행한다.

```bash
"$PY" index.py
"$PY" search.py "찾을 내용"
```

Windows (PowerShell):

```powershell
$env:KS_VAULT = "$HOME\Documents\MyVault"
$s = Read-Host "키 입력" -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new("", $s).Password
.\setup.bat
$PY = "$HOME\.local\share\knowledge-search\.venv\Scripts\python.exe"
& $PY index.py --dry-run
```

**여기서 멈추고 목록을 확인한다.** 동의할 때만 다음을 실행한다.

```powershell
& $PY index.py
& $PY search.py "찾을 내용"
```

Gemini로 임베딩하려면 `common.py`의 `EMBED_PROVIDER`를 `"gemini"`로 바꾸고 `GEMINI_API_KEY`를 같은 방법으로 넣는다. `--rerank`와 `moc.py --llm`은 OpenAI 키가 따로 필요하다.

## 설계 메모

- **색인 하나 = 대상 폴더 하나.** 대상 폴더나 임베딩 모델을 바꾸면 섞이지 않게 멈추고 `--rebuild`를 요구한다(전체를 다시 임베딩하므로 다시 과금)
- **제외:** 점(`.`)으로 시작하는 폴더는 항상, 그 밖에는 `common.py`의 `EXCLUDE_DIRS`(`_private`·`processed`·`_moc`·`_moc_vector`). 심볼릭 링크는 따라가지 않는다. 제외 폴더 자체를 대상으로 지정하면 멈춘다. 제외한 노트는 다음 색인 때 검색에서 빠진다
- **지원 공급자:** `openai`·`gemini`. 로컬 모델은 `embed()`에 함수를 하나 추가해야 쓸 수 있다
- 인덱스(venv·DB)는 **Vault 밖**(`~/.local/share/knowledge-search`) — 클라우드 동기화 폴더의 충돌 회피
- `~/.local/share/knowledge-search/db`에 다른 도구가 만든 색인이 이미 있으면(설정 기록 `meta.json`이 없다) `--rebuild`가 멈춘다. 그 색인을 지우지 않기 위해서다
- 원본 마크다운이 진실의 원천 — DB는 언제든 다시 만들 수 있는 캐시. 민감한 노트를 잘못 색인했다면 이 폴더의 `db/`를 지우고 다시 만든다. 같은 자리에 `db.old/`·`db.new/`가 남아 있으면 함께 지운다
