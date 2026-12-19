# Changelog

## [2026-12-19] — B8 실제 실행 점검

교재 순서대로 설치부터 OpenAI·Gemini 색인, 검색, 재순위, 주제 지도까지 실제 키로 돌려 본 결과.

- `setup.sh`·`setup.bat`: 다시 돌리면 "가상 환경이 이미 있다"며 멈추던 문제(문제 해결 표는 다시 돌리라고 안내한다)
- `knowledge-search`: 같은 폴더에 다른 도구가 만든 색인(설정 기록 없음)이 있으면 `--rebuild`가 지우지 않고 멈춤
- B8: 없는 내용을 물어도 결과가 나온다는 점과 점수의 뜻을 안내
- 체크리스트: 키워드 검색이 본문만 본다는 점, 새 오류 문구의 대응. README: `refresh.sh`는 macOS·Linux 전용

## [2026-12-19] — 검색 코드 점검

- `knowledge-search`: 복구용 재구축이 실패해도 지난 사본을 남겨, 평소 갱신이 계속 멈추게 함(전에 색인한 범위보다 넓게 보내지 않게)
- `knowledge-search`: 색인 표만 사라지고 설정이 남은 경우에도 대상이 다르면 멈춤
- `knowledge-search`: `--dry-run`이 실제로 보내는 글(제목·소제목·본문, 본문이 없으면 제목과 태그)을 셈
- `knowledge-search`: 색인한 뒤 옮기거나 지운 노트는 다음 갱신 전에도 검색 결과와 주제 지도에 넣지 않음(재순위·주제명 전송에서도 빠짐)
- `knowledge-search`: 지도 폴더에 직접 만든 심볼릭 링크가 있으면 지우지 않고 멈춤

## [2026-12-18] — 최종 점검 반영

- `knowledge-search`: `KS_VAULT`나 `--target`을 제외·숨김 폴더 아래로 잡으면 멈춤. Vault 밖의 폴더는 `--target`으로 색인할 수 없음
- `knowledge-search`: `--rebuild`는 새 색인을 끝까지 만든 뒤 바꿈. 중간에 실패하거나 읽지 못한 노트가 있으면 기존 색인이 남음
- `knowledge-search`: 주제 지도는 새 파일을 쓴 뒤 지난 파일을 치우고, 링크를 따라가 덮어쓰지 않음. 백틱 4개로 연 코드 블록 안의 제목 오인 수정
- Vault 규칙 예시에서 `--rerank` 제거(별도 전송이라 승인했을 때만). 검색 스킬은 Vault 안에만 설치
- B8: 승인 폴더가 여럿이면 하나만 고름. `--rerank`는 별도 전송에 동의했을 때만. 키가 필요한 명령은 키를 넣은 터미널에 직접 붙여 넣음. B0: 사례가 없어도 예시로 완료 가능
- README를 다시 씀: 시작하기를 맨 앞에 두고, 두 가지 길과 처음 보는 말을 표로 풀이. 심화 전에 알아 둘 전송 범위를 모음
- `knowledge-search`: 대소문자만 바꾼 제외 폴더 이름(`_Private`)도 막음. 열지 못한 하위 폴더가 있으면 색인을 멈춤(빠진 색인이 기존 색인을 대신하지 않게)
- `knowledge-search`: 지난 시도의 찌꺼기를 못 지우면 멈춤. 설정 파일과 주제 지도는 임시 파일에 쓴 뒤 통째로 바꿈
- `knowledge-search`: 이름의 대소문자만 다른 직접 만든 지도 파일(`_index.MD`)을 덮어쓰지 않음. 닫는 코드 펜스 뒤에는 공백과 탭만 허용. `refresh.sh --moc`는 주제명을 LLM으로 보내지 않음
- 문제 해결표: `--rerank`는 전송에 동의했을 때만. 색인이 클 때 `db`를 먼저 지우지 않음. 키가 필요한 명령을 Claude에게 맡기는 방법
- `knowledge-search`: 확장자 대소문자는 운영체제 규칙을 따름. 임시 파일은 실패하면 지우고 기존 파일의 권한을 이음
- `knowledge-search`: 색인 설정(`meta.json`)을 색인 폴더 안으로 옮김. 재구축 때 색인과 설정이 한 번에 바뀌고, 색인을 지우면 설정도 함께 지워짐. 남은 지난 사본(`db.old`)은 되살리지 않음. 사본만 남고 색인이 없으면 평소 갱신은 몇 번을 돌려도 멈추고 `--dry-run` 확인 뒤 `--rebuild`를 요구(전에 색인한 범위보다 넓게 보내지 않게). 사본은 재구축이 끝나면 지움

## [2026-12-17] — 전체 재검토 반영

### Fixed (수정) — `knowledge-search` (심화 B8)

- `_private/`와 숨김 폴더(`.trash`·`.obsidian`·`.claude`)의 노트가 임베딩 공급자에게 전송되던 문제. 심볼릭 링크는 따라가지 않고, 제외 폴더를 대상으로 지정하면 멈춤
- 한 폴더를 색인하면 이름이 비슷한 다른 폴더의 색인이 지워지던 문제, 읽기에 실패한 노트의 색인이 지워지던 문제
- 대상 폴더나 임베딩 모델을 바꿔도 옛 색인과 섞이던 문제 → 멈추고 `--rebuild`를 요구
- `refresh.sh`가 실패해도 "완료"를 표시하고, `--dry-run`이 실제로 색인하던 문제
- 주제 지도를 다시 만들면 옛 파일이 쌓이고 손으로 만든 `_moc/`를 덮어쓸 수 있던 문제 → 전용 폴더 `_moc_vector/`
- `--tag`에 따옴표가 있으면 멈추고, 비슷한 이름의 태그까지 잡히던 문제
- 키워드 검색·재순위 실패를 숨기지 않고 화면에 알림. 코드 블록 안의 `#`을 제목으로 읽던 문제
- 재순위·주제명 모델 교체(`gpt-4o-mini`는 2027-01-14 종료 예정). 설치 스크립트의 패키지 버전 고정

### Changed (변경)

- **색인을 다시 만들어야 한다:** 이전 버전으로 만든 색인은 `index.py --rebuild` 후 사용
- **튜터:** 퀴즈 전에 산출물을 확인한다(Phase B 0단계). 건너뛰기는 설명만 줄인다. 워크샵 창과 Vault 창 구분, `progress.md` 위치 고정, B6·B7을 건너뛰어도 B8을 한 번 안내
- **B1:** 검색해도 되는 폴더를 먼저 정하고 뒤 블록에서 계속 쓴다. 루트 지도는 Obsidian 편의 `index.md`를 이어 쓴다. 날짜는 `date`, 없으면 `created`
- **B2·B3:** 검색 스킬의 복사 원본·대상 경로와 호출(`/knowledge-find`)을 명시. 비어 있는 주제 지도를 쓰라고 하던 단계 정정
- **B6:** 점수 매기기 제거. **B7:** `_private/`는 팀 레포 밖에 둔다
- **B8:** 전송 목록 확인 → 작은 폴더 → 본 색인 순서, 키는 숨김 입력, 로컬 모델은 확장 과제로 정정, 비용표에 검색·재순위·주제명 추가

### Added (추가)

- `scripts/check_blocks.py`, `scripts/test_knowledge_search.py`
- LICENSE: 실습용 복사·수정과 팀 안에서의 전달을 허용한다고 명시

## [2026-11-14] — 공식 문서 대조 반영

### Changed (변경)

- **B2 검색 스킬 설치 위치 보강:** "Vault에 두면" → "Vault의 `.claude/skills/knowledge-find/`(또는 `~/.claude/skills/knowledge-find/`)에 복사하면". 스킬은 이 위치에 있어야 인식된다 (EXPLAIN·Step 2).
- README 시리즈 위치 표기를 로드맵 기준(Lv.1~Lv.4 + 선택 분기)으로 교체.
- README: "시리즈의 마지막 단계" → 선택 분기의 두 번째 편 (연작 확장 반영)

## [2026-07-01] — 튜터 UX 개선 (설명 압축·단축키 견고화·자동 진행)

### Changed (변경)

- **STOP PROTOCOL Phase A:** EXPLAIN을 각 블록 상단 **🎙️ 설명 대본(≤6줄)** 기준으로 압축 설명하도록 명시. reference 원문 복붙·낭독 금지 → 장황한 설명 해소.
- **STOP PROTOCOL Phase B:** 퀴즈 채점·`progress.md` 갱신 후 **확인 없이 같은 턴에서 다음 블록 자동 진행**. "다음" 수동 타이핑 마찰 제거(선택 B6·B7·심화 B8·트랙 마지막만 1회 확인 — 특히 B8은 비용·설치로 필수 확인, "그만/멈춰"로 언제든 정지).
- **B2 단축키 표기 제거:** grep 설명의 "통합 Ctrl+F"·"AI가 Ctrl+F로" 은유를 키 없는 표현("글자 그대로 찾아주는 도구", "글자 검색")으로 치환. obsidian 편 단축키 제거와 정합.

### Added (추가)

- 전 9블록(B0~B8) EXPLAIN 상단에 **🎙️ 설명 대본** 콜아웃(낭독용 요약, 세부는 물을 때만).
- SKILL "절대 하지 않을 것"에 **reference 밖 단축키·명령 지어내기 금지** 가드레일(확실한 진입점=명령 팔레트).

> 근거: obsidian 편과 공통 구동 피드백(장황·무효 단축키·자동진행) 동반 반영. 두 편 STOP PROTOCOL 동기화.

## [2026-06-30] — council 2차 평가 반영 (정확성·페다고지)

### Changed (변경)

- **정확성 정정 (중요):** "기본 트랙 = 설치·키·비용 0" → **"추가 설치·키·비용 0 (이미 쓰는 Claude Code 외)"**. Claude Code 자체는 계정/사용량 비용이 있음을 명시(README·SKILL·B0·safety-checklist). council 지적 — "무비용" 과장 제거.

### Added (추가)

- **B2:** grep 평이 은유("통합 Ctrl+F") + 에이전트 검색 **실패 사례**(어휘 불일치 "사과↔애플") + **"언제 벡터로 가나" 현실 기준 표**(수백=에이전트 / 수만+=벡터). → B8 진입 동기 선명화.
- **B5 캡스톤:** 질문 6→8 추가 — ⑦지속가능성("6개월 뒤에도 유지될 이유?") ⑧일상 루틴 연결. + 각 결정에 **B0 핵심원리6 재호출**(spaced repetition).
- **B1:** 안티패턴("폴더만 예쁜데 검색 안 되는 Vault") + **보안 카드**("AI에 넘겨도 되는/안 되는 지식" 데이터 분류, 민감 노트 검색 제외).

> 근거: `00_inbox/2026-06-30_워크샵-연작-개선점-평가_council_v0.1.0.md` (3채널 ~9.2/10, "완성형, 갈아엎지 마라" + 가치있는 보강만 반영). 직무사례집·페르소나진단 등은 강의 운영 영역이라 repo 미반영.


이 워크샵의 주요 변경 이력. 형식은 [Keep a Changelog](https://keepachangelog.com/) 기반. 시리즈 공통 표준은 제작자 내부 문서 `workshop-series-standard`를 따른다.

## [2026-06-29] — 두 트랙 재구성 (기본 Claude-only / 심화 벡터)

### Changed (변경)

- **기본 트랙 = Claude Code only** 로 전면 재구성. 임베딩·API 키·파이썬·비용 없이 **에이전트 검색**(질의확장→grep→읽기→추론)으로 의미 검색. council ②(대상·환경 미스매치) 정면 해소.
- B0~B5 전면 재작성: B0 누적의벽(해법=구조화+에이전트검색) · B1 검색을 위한 구조화 · B2 에이전트 검색 · B3 검색 품질(Claude only) · B4 MOC(Claude가 생성, KMeans 제거) · B5 운영(색인 없어 갱신 부담 0).
- 기존 임베딩 중심 블록(구 B1 설계·B2 인덱스·B3 하이브리드) → **심화 B8 한 블록으로 통합·강등**.

### Added (추가)

- `references/block8-vector.md` — 심화 벡터 RAG(임베딩·하이브리드·재순위), **멀티 LLM(OpenAI/Gemini/로컬)**.
- `templates/vault-search-skill/SKILL.md` — 기본 산출물: Vault 에이전트 검색 스킬(`knowledge-find`). 파이썬 없음.
- `templates/knowledge-search/common.py`에 `EMBED_PROVIDER`(OpenAI↔Gemini) + `_embed_gemini` 추가. setup에 `google-genai`.
- B5에 **"사람용 의미 검색"** 섹션 격상 — Smart Composer(Vault RAG·멀티 LLM)·Smart Connections를 사람 뷰로, **로컬 임베딩(Ollama bge-m3 등)=키리스** 강조. 에이전트 검색과 짝.
- **페다고지 보강 (원리+스스로 설계):** B0에 "핵심 원리 6" 카드(단계 너머 추론용), B5 끝에 "내 지식체계를 직접 설계하기" 캡스톤 성찰 6문(복사 아닌 자기 설계 유도). 목표 = 똑같이 따라하기 아닌 "기본·원리 + 스스로 고민·구축".

### Removed (삭제)

- 구 `block1-design.md` · `block2-index.md` · `block3-quality.md` (신규 구조로 대체).

> 결정 근거: 사용자 요청 — 기본은 Claude Code only, 심화로 OpenAI/Gemini 등 멀티 LLM 추가. council 평가의 최대 약점(②대상적합성)을 구조적으로 해결.

## [2026-06-29] — 시리즈 정합성 (역방향 전제)

### Changed (변경)

- **별도 1.5편(브리지) 신설하지 않기로 결정.** 근거: 학습자는 lv1→lv2→obsidian을 거쳐 도착 — lv2(Claude Code 유창성) + **obsidian B7("Claude가 스킬 스캐폴딩")** 으로 런웨이가 이미 깔림. 이 편 B2~B5는 그 패턴의 반복. 진짜 새것은 API 키 하나뿐.
- **역방향 전제 정비** — README에 "사전 숙지(거쳐온 편)" 섹션 추가: lv1·lv2·obsidian 역방향 링크 + 각 편이 주는 전제 역량. (순방향 "다음 편" 링크는 의도적으로 두지 않음.)
- **프레이밍 전환** — "절벽"→"마지막 계단". 난이도 "★★★~★★★★ (경로 이수자 기준)". obsidian B7 ↔ 이 편 동일 패턴 연결을 README·SKILL에 명시.

## [2026-06-29] — council 평가 반영 (즉시 4건)

### Changed (변경)

- **난이도·시간 정직화** — README·SKILL: 난이도 ★★★☆☆~★★★★☆ 범위, 소요 ~90~150분(환경 셋업 포함). "솔직한 진입장벽" 콜아웃 + 대상에 "터미널·API 거부감 없는" 명시.
- **지휘자 톤** — "코드를 직접 치지 않고 Claude에게 시킨다(PM처럼)" 원칙을 SKILL 실행형 규칙 + B2~B5 콜아웃에 반영.

### Added (추가)

- `templates/knowledge-search/setup.bat` — Windows 셋업(기존 mac/linux `setup.sh`와 짝). common.py와 동일 경로(`~/.local/share/knowledge-search`).
- `templates/safety-cost-checklist.md` — 안전(키·민감노트·원본불변)·비용·흔한 오류표·한국어 검색 기대치 1장. SKILL·B2·B5·README에서 연결.
- README: OS 분기·비용 미리보기·Windows 문제해결 행.

> 근거: `00_inbox/2026-06-29_워크샵-knowledge-유효성-평가_council_v0.1.0.md` (3채널 종합 ~7.5/10, ④차별성 9.3 / ②대상적합성 5.0). 1.5편 브리지는 위 "시리즈 정합성" 항목대로 **불필요 결정**. 90분 다이어트(B4 KMeans 선택화)는 **미채택** — B4(지식지도)는 차별 요소라 필수 유지하되, 알고리즘 이해를 지휘자 톤(Claude에 시키고 결과만 판정)으로 경량화해 시간 부담을 낮춤.

## [2026-06-29] — 최초 작성 (v1.0)

### Added (추가)

- `session-knowledge` 튜터 스킬 — Vault에 쿼리타임 RAG(의미검색)·주제 지도(MOC)를 붙이는 Lv.3 세션. session-obsidian(두 번째 뇌 I)의 다음 레벨 확장.
- SKILL.md 라우터 (STOP PROTOCOL·진도 영속화·적응형·실행형 안전 규칙·블록 라우팅 B0~B7)
- references 전 8블록 (각 EXPLAIN→EXECUTE→QUIZ, P1 성공기준 + P3 회상·적용 퀴즈):
  - B0 누적의 벽 / B1 검색 레이어 설계 / B2 인덱스 구축 / B3 검색 품질(하이브리드·재순위)
  - B4 지식 지도(MOC) / B5 운영(refresh·prune·이원화) / B6(선택) 자가평가 / B7(선택) 팀 확장(개념)
- `templates/knowledge-search/` — 작동하는 검색 엔진 코드 (common·index·search·moc·setup·refresh + README). 하이브리드(벡터+BM25 RRF)·재순위·마크다운 청킹·증분·prune·FTS 포함. py_compile·bash -n 검증 통과
- `templates/progress-template.md`, `templates/vault-claude-md-snippet.md`
- README(자가학습 핸드북), LICENSE, `.markdownlint.jsonc`, `.gitignore` (시리즈 공통)

### 비고

- 시리즈 사슬: lv1 → lv2 → obsidian(두 번째 뇌 I) → **knowledge(두 번째 뇌 II)**
- 외부 의존: OpenAI API 키(임베딩·재순위), uv·Python 3.13, LanceDB
- 미발행: GitHub 푸시는 사용자 확인 후
