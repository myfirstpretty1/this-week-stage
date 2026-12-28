# 🎭 이번 주 무대 — AI가 추천한 공연, 이번 주말 진짜 무대에 올라 있나?

> **GenRank.com이 기록한 ‘AI 6곳이 부른 공연 이름’**과 **공연예술통합전산망(KOPIS)의 ‘오늘 실제 공연 상태·가격·예매처’**를 이름으로 이어 붙여,
> 지금 진짜 무대에 올라 있는 공연만 고르게 해 주는 정적 웹서비스입니다.

- 로컬 경로: `/workspace/projects/this-week-stage/`
- 스택: **Python 3.12 + Jinja2 정적 사이트 생성기(SSG)** → `dist/` 완성 HTML 1,819쪽 (Node 없이 빌드)
- 데이터: **GenRank.com API v2 실측** + **KOPIS OpenAPI 실측** (둘 다 라이브 연결, 데모·가짜 값 없음)
- 기준 시점: `2026-12-28(월)` · 측정 주 `2026-53주 (2026-12-27 측정, 방법론 v7.3)`

---

## 1. 지금 화면에 뜨는 실제 숫자 (2026-12-28 실측 빌드)

| 항목 | 값 | 출처·계산 |
|---|---|---|
| 질문 | 6개 (뮤지컬·연극·아이랑·음악 페스티벌·겨울 축제·지역 축제) | GenRank.com `2026-53주` |
| AI 모델 | 6곳 (ChatGPT · 네이버 AI 브리핑 · Claude · Gemini · 구글 AI 개요 · 네이버 AI탭) | `/questions/results` |
| AI가 부른 고유 공연·축제 | **54편** (질문 top10 60행 → 중복 제거) | |
| KOPIS 공연과 이름이 이어진 편수 | **26편** (정규화 완전 일치 + 승인 별칭) | `docs/accuracy.md` |
| KOPIS 미등록 | **28편** (지자체 축제 다수 포함) | `src/lib/naming.py` 규칙 |
| 오늘(월) 실제 회차가 있는 AI 추천 공연 | **8편** (전국 = 서울) — 나머지 15편은 월요일 **휴연** | KOPIS `dtguidance` 요일별 회차 |
| 이번 주말(토·일) 볼 수 있는 AI 추천 공연 | **22편** (서울 18편) | |
| AI가 한 번도 부르지 않은 오늘의 공연 | 전국 **77편** · 서울 **58편** | KOPIS 등록 공연 − AI top10 |
| 오늘 공연 중인 AI 추천 공연 평균 시작가 | **53,750원** (최고 60,000원, 무료 0편) | KOPIS `pcseguidance` |
| AI별 첫 선택이 가장 갈린 질문 | ‘아이랑 같이 보기 좋은 공연 추천해 줘’ — **6곳 중 6곳이 서로 다른 작품** | |

**오늘의 실제 발견**: 오늘은 월요일. GenRank.com 뮤지컬 질문 1~10위 중 8편(레베카·시카고·스위니토드·겨울왕국·미세스 다웃파이어·식스·해밀턴·오페라의 유령 40주년)은 KOPIS 공연시간표상 월요일 회차가 없어 **휴연**이고, 실제로 무대에 오르는 AI 추천 공연은 연극 8편(죽여주는 이야기·쉬어매드니스·한뼘사이·2호선 세입자·오백에 삼십·히든퍼즐·행오버·연극라면)입니다. AI 답변만 믿으면 “월요일에 뮤지컬 가자”가 됩니다 — 이 서비스가 잡아내는 바로 그 지점입니다.

---

## 2. 로컬 실행

```bash
cd /workspace/projects/this-week-stage
pip install -r requirements.txt          # Jinja2 · Pillow · fonttools · brotli
python3 scripts/build.py                 # dist/ 생성 (약 70초, 페이지 1,819 · OG 951장)
python3 -m http.server 4173 -d dist      # http://127.0.0.1:4173/
```

- 노드·번들러 없음. 데이터 스냅샷(`data/*/live.json`)이 저장소에 있어 **API 키 없이도 빌드·열람** 가능합니다.
- 데이터 갱신은 §7 참고(키는 서버 환경변수로만).

### 폴더 구조

```
this-week-stage/
├── scripts/
│   ├── fetch_data.py        # GenRank API v2 + KOPIS OpenAPI 수집 → data/*/live.json  (키는 env로만)
│   ├── build.py             # SSG: HTML 1,819쪽 · OG PNG 951장 · .ics 1,547개 · sitemap · robots · 404
│   ├── subset_fonts.py      # dist HTML에 쓰인 글자만 woff2로 서브셋 (Hahmlet·Pretendard·JetBrains Mono)
│   ├── screenshot.py        # 로컬 서버 + Playwright 스크린샷 (데스크톱/모바일/커튼/빈 결과)
│   ├── verify.py            # 폭 320/360/390/430/1280 가로 넘침·터치 44px·SEO 정적 점검
│   └── seed_demo_data.py    # (선택) 키 없이 미리보기용 데모 픽스처 생성 — 라이브가 있으면 쓰이지 않음
├── src/
│   ├── lib/data.py          # 스냅샷 로더(라이브 우선) · 매칭 · 요일별 회차 · 필터
│   ├── lib/textclean.py     # AI 답변 발췌 정리 — 마크다운 링크·잘린 URL 조각·UTM 쿼리·괄호 잔여물 제거
│   ├── lib/naming.py        # 이름 정규화/별칭 매칭(퍼지 금지, alias_only)
│   ├── lib/findings.py      # 화면의 ‘다섯 가지 사실’ 계산
│   ├── lib/ics.py           # .ics 캘린더 생성 (KTAS 서울 시간대)
│   ├── lib/og.py            # 1200×630 OG 이미지 렌더러(Pillow)
│   ├── templates/           # base, index(날짜 필터 뷰), show(티켓 상세), question, category, genre, region, venue, how, 404, _macros
│   ├── static/styles.css    # 에디토리얼 CSS (종이 #F4F1E8, 먹 #181611, 무대 레드 #B3261E 단일 강조)
│   ├── static/app.js        # 티켓 클릭 → 커튼 오버레이(CSS 트랜지션) · 공유 · 뒤로가기 · 포커스 트랩
│   ├── static/fonts/        # woff2 서브셋 4종
│   └── Hahmlet-Variable.ttf / Pretendard-*.otf / JetBrainsMono-Variable.ttf  (원본, OFL)
├── data/
│   ├── genrank/live.json    # GenRank.com API v2 스냅샷 (2026-53주)
│   ├── kopis/live.json      # KOPIS 스냅샷 (공연 534편 · 공연장 369곳)
│   ├── aliases.csv          # 사람이 승인한 이름 별칭 (alias / alias_only)
│   └── site.json            # 기준일·주간·지역·장르·base_url
├── docs/accuracy.md         # 매칭 26/54·미등록 28편 목록과 사유 (검수 기록)
├── reports/                 # build_report.json · layout_report.json · site_check.json · screenshots.json · fetch_log.jsonl
├── tests/test_lib.py        # unittest (매칭·요일 스케줄·findings·ICS·빌드 산출물)
├── downloads 경로         # 스크린샷: /workspace/downloads/GenRank-개발트랙/mvp_screenshots/
├── .env.example             # GENRANK_API_KEY · KOPIS_SERVICE_KEY · SITE_URL (값 없음)
├── vercel.json              # 정적 배포 설정 (buildCommand, outputDirectory=dist)
└── LICENSE
```

---

## 3. 첫 화면에서 하는 일

1. **첫 화면 1초**: 제목 없이 바로 `날짜(오늘/이번 토요일/이번 일요일) × 지역(전국·17개 시도) × 장르(전체·뮤지컬·연극·대중음악·클래식·축제·기타)` 칩. 칩을 누르면 정적 페이지 `/date/{날짜}/{지역}/{장르}/`로 이동하고, **그 날짜에 KOPIS 공연시간표상 실제 회차가 있는** AI 추천 공연 티켓만 남습니다.
2. **티켓(절취선 스텁)**: 왼쪽/위 — 공연명·공연장·러닝타임·가격·오늘 회차 시간·상태 도장(공연중=무대 레드) · `출처: GenRank.com · 2026-53주(2026-12-27 측정) · AI N곳 중 M곳 · 최근 4주 24편 중 K편` · 질문 링크. 오른쪽/아래 — **절취선(점선+펀치 구멍)과 ‘무대 열기 →’ 스텁**.
3. **티켓을 누르면**: 커튼 오버레이(CSS 트랜지션)로 `/show/{id}/` 내용이 아래에서 열림 →
   - 왼쪽(데스크톱) / 위(모바일): **실제 공연 정보** — 공연장 주소·기간·공연시간·런타임·관람연령·티켓 가격(`pcseguidance` 원문)·출연·제작·줄거리·**예매처 버튼(실제 `relateurl`: 네이버예약·예스24·인터파크·티켓링크·KOPIS 검색)**·**캘린더에 저장(.ics)**·**공유 링크 복사**·이번 주 날짜별 회차 표·같은 공연장의 다른 공연.
   - 오른쪽(데스크톱) / 아래(모바일): **왜 AI가 이 공연을 불렀나** — 몇 곳 AI가 언급했나(`AI 6곳 중 5곳` + AI별 체크/대시)·어느 질문에서 몇 위인지·최근 4주 추이(스파크라인+숫자)·AI 답변 발췌(실제 응답 인용) — **출처: GenRank.com · 2026-53주 · 질문 페이지 직접 링크 · 엔티티 페이지 직접 링크 · 카테고리 링크**.
   - JS 없이도 티켓은 그냥 `<a href="/show/{id}/">`로 이동합니다(진행형 향상).
4. **AI가 놓친 이 날의 무대**: 같은 조건에서 KOPIS에는 공연 중이지만 GenRank.com 질문 6개 top10 어디에도 없는 공연 목록(서울 오늘 58편 중 8편 먼저 보여 주고 전체 수 안내).
5. **이번 주 숫자 다섯 가지**: 각각 숫자 + 계산식 + 링크(질문·엔티티·탭 이동) — §6.
6. **질문 6개 / 장르 / 지역 / 공연장 / 카테고리 순위** 개별 페이지. 모든 수치 옆에 `출처: GenRank.com`과 측정 주, 원문 링크.

---

## 4. 쓰는 GenRank.com API v2 경로 (실측)

| 경로 | 쓰는 곳 | 화면에서 |
|---|---|---|
| `GET /runs?weeks=3` | 완료된 최신 측정 주·방법론 버전 확인 | `2026-53주 (2026-12-27 측정) · 방법론 v7.3` |
| `GET /categories/{key}/questions` | 추적 질문 목록(6개: `entertainment-best-general-5/-7/-9/-4`, `cultural-best-general-5`, `cultural-best-general`) | 질문 페이지 6개 |
| `GET /questions/results?slugs=…` | 이번 주 AI별 응답(답변 상태·엔티티·발췌) | AI별 언급 수 · AI별 첫 선택 · 발췌 인용 |
| `GET /questions/{slug}/history?weeks=4` | 최근 4주 언급 편수(cells)·추이 | `최근 4주 24편 중 21편`, 스파크라인 |
| `GET /categories/{key}/rankings?limit=10` | 카테고리 순위(점수·이전 순위) | `/category/{key}/` |
| `GET /categories/{key}/matrix?limit=15` | 최근 4주 AI 모델별 언급 횟수 | `/category/{key}/` 히트맵 표 |

- 응답은 `ETag` → `If-None-Match`로 캐시(`.cache/http`), 304면 기존 본문 재사용. `429/503`은 `Retry-After`만큼 대기 후 1회 재시도. 호출 기록은 `reports/fetch_log.jsonl`에 남기며 응답 헤더의 남은 호출(`X-RateLimit-Remaining` / 월간)을 기록합니다.
- 수집 호출은 하루 1회 기준 **약 15회**로 묶었습니다(카테고리 2개 · 질문 결과 1회 벌크 · 히스토리 6 · 순위 2 · 매트릭스 2 · runs 1).
- 원문 링크: 질문 `https://www.genrank.com/ko-kr/q/{slug}`, 엔티티 `https://www.genrank.com/ko-kr/e/{slug}`, 카테고리 `https://www.genrank.com/ko-kr/c/{key}`.

## 5. 쓰는 KOPIS OpenAPI 경로 (실측)

| 경로 | 쓰는 곳 | 화면에서 |
|---|---|---|
| `GET /pblprfr?stdate=YYYYMMDD&eddate=…&cpage&rows=100` | 오늘-7일 ~ 오늘+45일 공연 목록 전체 페이지(2,068건) | 공연명·기간·공연장·지역·장르·상태 |
| `GET /pblprfr/{mt20id}` | 매칭 공연 + 오늘 공연 중 + 이번 주 시작 공연 상세(520건) | 가격(`pcseguidance`)·공연시간(`dtguidance`)·러닝타임·연령·출연·줄거리·예매처(`relates/relate`) |
| `GET /prfplc/{mt10id}` | 공연장 상세(369곳) | 주소·좌석수·수유실·주차·전화·홈페이지 |
| `GET /prffest?stdate=…&eddate=…` | 축제 목록(오늘~+370일)에서 GenRank 엔티티와 이름이 맞는 축제(예: 워터밤 [서울]) | 축제 매칭 |

- 상세·공연장 XML은 `.cache/kopis/`에 캐시하고, `prfstate`나 종료일(`prfpdto`)이 그대로면 다시 받지 않습니다. 목록은 매번 21쪽(약 15초).
- 상태 판정은 원문 `prfstate`(‘공연중/공연예정/공연완료’)와 별개로 **날짜 + `dtguidance` 요일별 회차**로 다시 계산합니다: 기간 안+그 요일 회차 있음 → **공연중**, 기간 안+그 요일 회차 없음 → **휴연**, 시작 전 → **예정**, 종료 후 → **종료**, 이어지는 공연 없음 → **미등록**.
- 가격은 `pcseguidance`의 최저가(원). `무료`는 0원, 문구 없음은 `가격 확인 필요`(평균에서 제외).
- 출처 표기: 모든 공연 정보 옆에 `공연 정보 출처: 공연예술통합전산망(KOPIS)` + 원문 링크(`relates`). “변경될 수 있으니 예매 전 예매처에서 다시 확인” 문구를 상세 페이지에 둡니다.

## 6. 숫자 세는 법 (화면의 모든 수치)

계산식은 `src/lib/findings.py`, 전체 설명은 `/how/` 페이지에 공개합니다.

- **01 고유 편수** = 질문 6개 × top10 60행의 엔티티 slug 중복 제거 = 54편. 이 중 26편이 KOPIS와 연결, 28편은 미등록.
- **02 오늘 공연 중 vs 놓친 무대** = `runs_on(today)` 공연 수. AI 추천 8편(서울 8), AI가 부른 적 없는 공연 58편(서울).
- **03 첫 선택 분산** = 각 AI 응답의 첫 번째 이름을 정규화해 묶음. ‘아이랑 같이 보기 좋은 공연 추천해 줘’ → 6곳 중 6편.
- **04 겨울 축제 1위의 오늘 상태** = ‘겨울 축제 추천해 줘’ 1위 ‘화천 산천어축제’ → KOPIS 미등록(지자체 축제는 KOPIS 공연 등록 목록에 없음).
- **05 가격** = 오늘 공연 중 AI 추천 8편의 시작가 평균 53,750원 · 최고 60,000원(쉬어매드니스 [대학로]) · 무료 0 · 미확인 0.
- 주말 편수 = 토·일 중 하루라도 `runs_on`인 AI 추천 공연 수(22편, 서울 18편).
- **많이 불린 횟수이지 품질 순위가 아닙니다** — 질문 페이지·상세 페이지·푸터에 명시. GenRank.com은 어떤 공연도 추천·보증하지 않습니다.

## 7. 데이터 갱신 (키는 서버 환경변수로만)

```bash
export GENRANK_API_KEY="…"     # 저장소·로그·화면에 절대 남기지 않음
export KOPIS_SERVICE_KEY="…"
python3 scripts/fetch_data.py --all      # 또는 --genrank / --kopis
python3 -m unittest discover -s tests -v
python3 scripts/build.py
python3 scripts/subset_fonts.py && python3 scripts/build.py   # 글자 추가 시
python3 scripts/verify.py                # (Chromium이 있는 환경) 레이아웃·SEO 점검
python3 scripts/screenshot.py            # 스크린샷 재생성
```

- 키는 `os.environ`에서만 읽습니다(`.env.example`에는 이름만). 수집 로그·캐시 파일명·HTML 어디에도 키를 쓰지 않습니다(`verify.py`가 `grk_…` 패턴 0건 확인).
- GenRank.com 키 발급: GenRank.com Data 라이선스 동의 후 키 발급 → `GENRANK_API_KEY`.
- KOPIS 키 발급: 공공데이터포털/코피스 OpenAPI 활용신청 → `KOPIS_SERVICE_KEY` (일 1,000회 한도 안에서 상세 520건+공연장 369건+목록 21회 사용, 첫 수집 약 3분 · 이후 캐시로 수십 초).
- 키가 없거나 수집 실패 시: 직전 `live.json` 유지, 그것도 없으면 `seed_demo_data.py` 데모 픽스처로 빌드되며 화면 상단에 **‘KOPIS 연동 대기 · 일정 데모’ / ‘GenRank.com 공개 스냅샷’ 도장**이 뜹니다(실측인 척하지 않음). 지금 저장소의 `live.json`은 둘 다 실측입니다.
- 날짜 기준은 `data/site.json`의 `today`(2026-12-28)와 `date_window`(7일). 다음 주에 갱신할 때는 `today`·`date_window`를 바꾸고 `fetch → build`를 다시 실행합니다.

## 8. 라우트와 SEO

| 라우트 | 쪽수 | 내용 |
|---|---|---|
| `/` | 1 | 오늘 · 서울 · 전체 (홈) |
| `/date/{YYYY-MM-DD}/{region}/{genre}/` | 882 | 7일 × 18지역 × 7장르 필터 결과 + 빈 결과 안내(가까운 날짜 제안) |
| `/show/{mt20id}/` | 534 | 티켓 상세(커튼 오픈 상태) · Event JSON-LD · .ics |
| `/venue/{id}/` | 369 | 공연장 정보와 이번 주 공연 |
| `/q/{slug}/` | 6 | GenRank.com 질문 순위 10 + AI별 답변 + 오늘 무대 |
| `/category/{key}/` | 2 | GenRank.com 카테고리 순위 + AI별 언급 매트릭스 |
| `/genre/{slug}/`, `/region/{slug}/` | 6 · 17 | 장르·지역별 오늘 무대 |
| `/how/` | 1 | 계산식·출처·한계 공개 |
| `/404.html`, `/robots.txt`, `/sitemap.xml` | | `noindex` 없음, sitemap 1,818 URL |
| `/og/{key}-{hash}.png` | 951 | 페이지별 1200×630 OG 이미지 |
| `/ics/{id}.ics` · `/ics/{id}-{date}.ics` | 1,547 | 캘린더 저장용 (서울 시간대, 장소 포함) |

모든 페이지: `<title>`, `<meta name="description">`, `rel=canonical`, `og:*`(+`og:image` PNG), 트위터 카드, JSON-LD, 내부 링크는 전부 정적 파일로 해결(0건 깨짐). 첫 HTML에 실제 콘텐츠(티켓·숫자·표)가 들어 있는 SSG입니다.

## 9. 디자인 원칙 (공식 감점 요소 0)

- 종이 바탕 `#F4F1E8` · 먹색 잉크 `#181611` · 보조 잉크 `#5D584D` · 헤어라인 `#D6CEBE` · **무대 레드 `#B3261E` 단 하나만 강조**(공연중 도장·예매 버튼·스텁). 보라/파랑 그라데이션·글로우·유리 효과 없음(`gradient`/`box-shadow` 0건).
- 이모지 아이콘 없음 — 1px 선 SVG 아이콘(커튼·캘린더·공유·화살표·외부링크·검색)만. 카드 격자·왼쪽 색띠 카드 없음(행 구분은 1px 헤어라인, 발췌는 위아래 규칙선).
- 극장 프로그램북 감성: 명조 **Hahmlet** 제목(+세리프 숫자), **Pretendard** 본문, **JetBrains Mono** 티켓 번호·측정 주·수치. 티켓 절취선은 점선 + 펀치 구멍 반원 + `No. 2026-53-PF302516` 스텁.
- “AI 기반 · 한눈에 · 인사이트 · 스마트한” 빈말 0건. 모든 문장은 숫자와 출처로 끝냅니다.
- 모션 최소: 커튼 오버레이(올라오며 열림)만, `prefers-reduced-motion`에서는 즉시 표시.
- 접근성: 본문 16px, 조작 요소 44px(터치), 칩 `aria-pressed`, 오버레이 `role=dialog` + 포커스 트랩 + Esc, `aria-label`, 키보드 포커스 링.

## 10. 검증 결과 (이번 빌드 실측)

| 점검 | 결과 | 기록 |
|---|---|---|
| 빌드 | 성공 · HTML **1,819쪽** · sitemap 1,818 · OG 951 · .ics 1,547 (약 70초) | `reports/build_report.json` |
| 레이아웃 | 폭 320·360·390·430·1280 × 7개 대표 페이지 **가로 넘침 0건** | `reports/layout_report.json` |
| 정적 SEO | title/description/canonical/og:image 누락 0 · 내부 링크 깨짐 0 · noindex 0 · 비밀번호 패턴 0 | `reports/site_check.json` |
| 단위 테스트 | `python3 -m unittest discover -s tests` 통과 | `tests/test_lib.py` |
| 스크린샷 | 18장 — 데스크톱(1280)·모바일(390)·티켓 상세·**커튼 열림 상태**·빈 결과·질문·방법 페이지 | `/workspace/downloads/GenRank-개발트랙/mvp_screenshots/` |
| 눈 검수 | `read_file`로 직접 확인(홈 데스크톱/모바일, 질문 순위표, 공연 상세, 커튼 오버레이, 빈 결과, 방법 페이지) · 2026-12-29 재검수: `AI 답변 원문 발췌`의 마크다운 링크·UTM URL 제거, 커튼 `닫기 ×` 버튼 여백·줄바꿈 없음 | |

스크린샷 파일명: `01_home_desktop_1280.png`, `02_home_findings_desktop_1280.png`, `04_question_desktop_1280.png`, `05_question_ranking_desktop_1280.png`, `06_show_desktop_1280.png`, `08_how_desktop_1280.png`, `09_curtain_open_desktop_1280.png`, `10_home_mobile_390.png`, `11_home_tickets_mobile_390.png`, `13_show_mobile_390.png`, `15_question_mobile_390.png`, `17_empty_state_mobile_390.png`, `18_curtain_open_mobile_390.png` 외.

## 11. 심사 기준 대응표

| 기준 | 어디에 있나 |
|---|---|
| **독창성 + 데이터의 새 쓰임** (순위표·대시보드·비교표 금지) | GenRank.com ‘AI가 부른 이름’ × KOPIS ‘오늘 무대에 있나 + 가격 + 예매처’가**둘 다 있어야만** 성립. 질문 6개 top10 60행 × KOPIS 534편 중 실측 매칭 26편. ‘오늘 월요일 뮤지컬 8편은 휴연, 연극 8편만 무대 위’ 같은 날짜·요일 사실은 어느 한쪽 데이터만으로는 나오지 않음 |
| **첫 화면 1초 이해** | 헤드라인 아래 바로 날짜·지역·장르 칩. 모바일 390×844 첫 화면에 칩 3줄 + 첫 티켓이 들어옴 |
| **핵심 인터랙션** | 티켓 클릭 → `.curtain-sheet` CSS 트랜지션 커튼 오버레이 → 왼쪽/위 실제 공연 정보·예매 버튼·`.ics`·공유, 오른쪽/아래 AI 근거(AI N곳, 측정 주, GenRank.com 질문·엔티티 링크) |
| **공식 출처 규정** | 모든 데이터 블록에 `출처: GenRank.com`(나란히) + `2026-53주 (2026-12-27 측정)` + `/ko-kr/q|e|c/…` 직접 링크. KOPIS 공연 정보 옆 `공연예술통합전산망(KOPIS)` |
| **공식 감점 요소 0%** | §9 |
| **SEO·안정성** | §8 · SSG 1,819쪽 · robots/sitemap · 페이지별 title/desc/og:image/JSON-LD · 환경변수 키 · Mock/Demo 도장 · ETag/304 · 429/503 재시도 · 빈 결과/가까운 날짜/오류 안내 |
| **README** | 이 문서 |

## 12. 출처·라이선스

- **출처: GenRank.com** — GenRank.com API v2 데이터(2026-53주, 2026-12-27 측정, 방법론 v7.3). Data 라이선스(Terms §3)에 따라 인용, 측정 주와 원문 링크를 함께 표시하며 재가중·변형하지 않습니다. GenRank.com의 후원·보증이 아닙니다.
- **공연 정보 출처: 공연예술통합전산망(KOPIS)** — 예술경영지원센터 OpenAPI. 일정·가격·예매처는 변경될 수 있으니 예매 전 예매처에서 재확인.
- 글꼴: Hahmlet · Pretendard · JetBrains Mono (SIL OFL 1.1). 코드: MIT (`LICENSE`).

## 13. 알려진 한계

- KOPIS는 등록 공연 중심이라 지자체 겨울 축제(화천 산천어축제 등)와 일부 소규모 공연은 목록에 없습니다 → ‘KOPIS 미등록’으로 정직하게 표시(28편).
- 이번 주 밖에 시작하는 목록만 수집한 공연(14편)은 가격·출연 정보가 비어 ‘가격 확인 필요’로 표시됩니다.
- 공휴일 대체 일정(`HOL(...)`)은 회차 판정에 반영하지 않습니다(요일 회차 기준).
- ‘전남광주통합특별시’는 KOPIS 지역 표기대로 **광주·전남**으로 묶어 표시합니다.
- GenRank.com 질문 순위는 4주 언급 분포 기반이라 주마다 흔들립니다 → 측정 주를 항상 함께 표시.
- 배포는 하지 않았습니다(로컬 빌드·검증까지). GitHub 푸시·Vercel 배포 명령은 별도 보고 참고.
