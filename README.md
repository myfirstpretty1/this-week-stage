# 🎭 이번 주 무대 — AI가 추천한 공연, 이번 주말 진짜 무대에 올라 있나?

> **GenRank.com이 기록한 ‘AI 6곳이 이번 주 답변에서 부른 공연 이름’**과 **공연예술통합전산망(KOPIS)의 ‘그 날 실제 회차·가격·예매처’**를 이름으로 이어 붙여,
> **AI 6곳을 채점하는 「AI 헛추천 성적표」**와 **오늘 진짜 무대에 올라 있는 공연**을 동시에 보여 주는 정적 웹서비스입니다.

- **라이브**: https://this-week-stage.vercel.app/ (Vercel 자동 배포 · GitHub `main` 푸시 → 재빌드)
- **저장소**: https://github.com/myfirstpretty1/this-week-stage (public)
- **기준일**: **2026-12-29(화) KST** — 고정 날짜가 아니라 **빌드 순간의 KST 오늘을 자동 계산**합니다.
- **스택**: Python 3.12 + Jinja2 정적 사이트 생성기(SSG) → `dist/` 완성 HTML **1,826쪽** (Node 없이 빌드)
- **데이터**: GenRank.com API v2 실측(`2026-53주`, 2026-12-27 측정, 방법론 v7.3) + KOPIS OpenAPI 실측(공연 534편 · 공연장 369곳)
- **시연 영상(60초)**: https://youtu.be/TtR5lS1Cqtc — `downloads/GenRank-개발트랙/이번주무대_v2_시연영상_60초.mp4`(58.9초 · 1280×720 · +faststart) YouTube 공개 업로드
- **제출 증거 한 장 정리**: [`EVIDENCE.md`](EVIDENCE.md) — **GenRank.com API v2 호출 코드는 `src/lib/genrank.py`(클래스 `GenRankClient`)**, 수집 스크립트 `scripts/fetch_data.py`가 이 클라이언트로 6개 경로를 호출합니다. 심사 항목별 코드·화면·검증 위치를 EVIDENCE.md에 모아 두었습니다.

| 데스크톱 홈 + AI 헛추천 성적표 | AI 헛추천 성적표 (스크롤) |
|---|---|
| ![홈 데스크톱](docs/screenshots/home-desktop-1280.png) | ![성적표](docs/screenshots/scorecard-desktop-1280.png) |
| **티켓 커튼 오버레이 (상세)** | **모바일 390 홈** |
| ![커튼](docs/screenshots/curtain-desktop-1280.png) | ![모바일 홈](docs/screenshots/home-mobile-390.png) |
| **모바일 성적표** | **모바일 커튼** |
| ![모바일 성적표](docs/screenshots/scorecard-mobile-390.png) | ![모바일 커튼](docs/screenshots/curtain-mobile-390.png) |

> 스크린샷은 **라이브 배포본**(`https://this-week-stage.vercel.app/`)에서 `scripts/screenshot.py --base … --tag live`로 촬영해 `docs/screenshots/`에 커밋한 것입니다.

---

## 1. v2 대개조 — 3인 AI 냉정 검수 P0 전부 수정

검수 리포트: `downloads/GenRank-개발트랙/3인AI_냉정검수_리포트.md` (ChatGPT Plus 모의 59.0/80 · Gemini · Meta Muse)

| # | 검수 지적 (P0) | v2에서 고친 것 | 실측 결과 (변경 전 → 후) |
|---|---|---|---|
| C1 | **‘오늘’ 날짜 고정(12-28)** — 12-29 접속 시 11편 불일치 | `src/lib/kst.py` — 빌드 순간의 **KST 오늘 자동 계산**(`SITE_TODAY`로만 덮어쓰기). 주간 창 밖이면 창 안으로 보정해 화면에 표시. 정적 HTML·성적표·.ics·표시 문구 모두 같은 `today` 사용. 날짜 페이지 회차 표시도 `오늘`/`1.2`로 그 날짜에 맞춤 | 기준일 `2026-12-28` → **`2026-12-29(화)`** 자동. 12-29 서울 이번 주 AI 추천 **16편**(0/6 제외 후) · 전국 18편 |
| C7 | **0/6곳 언급 공연이 AI 추천으로 노출** (연극라면·산타와 빈양말·소맥거핀) | `Snapshot`: 엔티티 `is_this_week`(이번 주 `mentioned_by_ids` ≥1)와 `ai_mentioned_max`로 **이번 주 AI 추천 / 최근 4주 누적 순위 전용(0/6)을 완전 분리**. `is_ai` 공연은 이번 주 언급 엔티티만 가질 수 있음(단위 테스트로 강제). 0/6 공연은 홈의 별도 ‘이번 주 AI 추천에서 뺀 무대’ 구역에 `이번 주 AI 0/6곳` 도장과 함께만 표기 | 고유 54편 → **이번 주 AI 추천 46편** + 누적 전용 8편. 12-29 서울 19편(엔진) → **16편**(연극라면·소맥거핀·산타와 빈양말 3편 분리). 전국 21 → 18편 |
| C4 | **`HOL(...)` 공휴일 회차 미반영** · 회차 시간 없는 공연이 ‘공연중’ | `parse_schedule`이 `HOL(...)` 파싱. 대한민국 공휴일(`src/lib/kst.py`)에는 `HOL` 회차를 요일 회차보다 우선 적용. `dtguidance`가 없는 14편은 **`시간표 미확인`(04)** 상태로 분리(공연중·휴연 어느 쪽으로도 세지 않고 보류) | **2027-01-01(신정)**에 `HOL(16:00)`만 있는 신년음악회 `PF307091`이 그 날만 공연중, 레베카 [서울]은 금요일 14:30·19:30 → **HOL 14:00·19:00** 적용. 1/1 이번 주 AI 추천 19편 |
| C2 | **KOPIS 미연결 28편(51.9%) ‘미등록’ 방치** | 문구를 **`KOPIS 일정 미확인`**으로 전면 교체하고, 홈에 28편 목록 + **공식 검색 링크**(KOPIS `pblprfr.do?searchKeyword=…` · 네이버 검색) + 사유 태그(페스티벌·지역행사 / 공연명 불일치·수집 범위 밖) + 질문 순위·최근 4주·이번 주 AI 수 표기. 질문 표의 미연결 행에도 검색 링크 | 미연결 28편(이번 주 AI 언급 24 + 0/6 4) 전부 링크·태그 부여. ‘미등록’ 단어 화면 0건 |
| C5 | **빈 조합 882쪽 색인 낭비** | 이번 주 AI 추천 **0편 날짜 조합 페이지 806쪽**에 `<meta name="robots" content="noindex,follow">` + `sitemap.xml` 제외. 필터 칩(날짜 7·지역 18·장르 7)마다 **실제 편수(`N편`)** 표시, 0편 칩은 비활성(`aria-disabled`, `.chip-zero`)으로 빈 화면 진입 차단 | 페이지 1,826(0편 806 noindex) · **sitemap 1,818 → 1,019 URL** (결과 있는 날짜 조합 76쪽만 색인) |
| C6 | **첫 화면 결론·차별점 부재** | 히어로에 결론 수치(“이번 주 AI가 이름을 올린 46편(54편 중 0/6 8편 제외) · 오늘 서울 실제 회차 16편”), 히어로 바로 아래 **「AI 헛추천 성적표」** | 아래 §2 |
| C8·C10·Muse | **AI별 정확도·킬러 피처 부재 · 수동 날짜 고정** | **「AI 헛추천 성적표」** 신규 (`/scorecard/`, `/scorecard/{날짜}/` 7일치 재계산) + 기준일 자동 계산 + 테스트 33개 | 아래 §2 · §6 |
| C3 | **README 깨진 로컬 경로·“배포 안 함” · 스크린샷 0** | 이 README 전면 정비, 라이브 스크린샷 `docs/screenshots/` 커밋·임베드, 저장소 Description·Homepage 설정 | §7 |

### 실제 집계 수치 (2026-12-29 KST 빌드 · GenRank 2026-53주 × KOPIS 2026-12-28 스냅샷)

| 항목 | 값 | 비고 |
|---|---:|---|
| 질문 6개 top10 행 | 60행 → 고유 **54편** | 중복 제거 |
| **이번 주 AI 답변에 이름을 올린 엔티티** | **46편** | `mentioned_by_ids` ≥ 1 · **이번 주 AI 추천** |
| **최근 4주 누적 순위 전용 (이번 주 AI 0/6곳)** | **8편** | 이번 주 AI 추천에서 제외 · 별도 표기 |
| KOPIS 연결 / **KOPIS 일정 미확인** | **26편 / 28편** | 이번 주 AI 추천 기준 연결 22편 · 미확인 24편 |
| **오늘(12-29) 실제 회차 확인 — 이번 주 AI 추천** | **전국 18편 · 서울 16편** | 0/6 누적 전용 3편(연극라면·소맥거핀·산타와 빈양말)은 제외 |
| 이번 주 AI 추천 46편 오늘 상태 | 공연중 17 · 휴연 2 · 예정 0 · 종료 3 · 일정 미확인 24 | 고유 엔티티 기준 |
| AI가 한 번도 부르지 않은 오늘의 공연 | 전국 181편 · 서울 133편 | 0/6 공연은 어느 쪽에도 세지 않음 |
| 시간표 미확인(`dtguidance` 없음) | 14편 | 오늘 서울 7편 · 공연중으로 세지 않음 |
| 이번 주말(토·일) 볼 수 있는 이번 주 AI 추천 | 20편 (서울 16편) | 토·일 중 하루라도 회차 있음 |
| 오늘 실제 회차가 있는 이번 주 AI 추천 평균 시작가 | **64,778원** (최고 90,000원 겨울왕국 [서울]) | 가격 있는 18편 · 무료 0 · 미확인 0 |
| 공휴일 `HOL` 적용일 | **2027-01-01(금)** | 1/1 이번 주 AI 추천 19편 |

전체 매칭·검수 표: [`docs/accuracy.md`](docs/accuracy.md) (스크립트 `scripts/accuracy_report.py`로 스냅샷에서 재생성)

---

## 2. 「AI 헛추천 성적표」 — 공연 목록이 아니라 AI 6곳을 채점하는 화면

Meta Muse 제안(검수 리포트 ③)을 첫 화면 히어로 바로 아래에 구현했습니다. (`/scorecard/` · `/scorecard/{YYYY-MM-DD}/`)

- **AI 6곳**(ChatGPT · 네이버 AI 브리핑 · Claude · Gemini · 구글 AI 개요 · 네이버 AI탭)이 이번 주 GenRank.com 질문 6개 top10 중 **답변에 이름을 올린 공연**(질문 간 중복 제거)을 모아, 그 날 KOPIS 일정으로 **관람 가능(공연중) / 휴연(헛추천) / 공연 예정 / 종료 / KOPIS 일정 미확인**으로 나눕니다.
- **총점(정확도) = 관람 가능 ÷ (관람 가능 + 휴연 + 예정 + 종료) × 100**. KOPIS 일정 미확인은 **관람 불가로 세지 않고 분모에서 제외**합니다.
- 날짜 칩(12.28~1.3, 오늘·어제·주말·공휴일 표시)을 누르면 그 날 회차·`HOL` 기준으로 **점수가 다시 계산**됩니다.
- 홈에는 오늘 성적표, `/scorecard/`에는 성적표 전체 + **질문 6개 × AI 6곳 매트릭스**(관람 가능/일정 확인) + 그 날 헛추천·예정·종료에 걸린 이름 목록.

**2026-12-29(화) 기준 성적표 (실측 · 숫자 조작 없음)**

| 순위 | AI | 추천(중복 제거) | 관람 가능 | 휴연 | 예정·종료 | 일정 미확인 | 검증 | 총점 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 01 | 네이버 AI 브리핑 | 19 | 7 | 0 | 0 | 12 | 7 | **100.0** |
| 01 | ChatGPT | 13 | 5 | 0 | 0 | 8 | 5 | **100.0** |
| 03 | Gemini | 24 | 10 | 1 | 0 | 13 | 11 | **90.9** |
| 04 | 네이버 AI탭 | 18 | 11 | 1 | 1 | 5 | 13 | **84.6** |
| 05 | Claude | 24 | 9 | 0 | 2 | 13 | 11 | **81.8** |
| 06 | 구글 AI 개요 | 15 | 4 | 1 | 0 | 10 | 5 | **80.0** |
| | **6곳 합계** | 113 | **46** | 3 | 3 | 61 | **52** | **88.5** |

- ‘휴연(헛추천)’은 공연 기간 안이지만 KOPIS `dtguidance`에 그 날 회차가 없는 경우, ‘예정·종료’는 그 날짜가 기간 밖인 경우입니다.
- 1위 동점(네이버 AI 브리핑·ChatGPT 100.0)은 관람 가능 편수 → 검증 편수 순으로 정렬합니다. 0/6곳(최근 4주 누적 전용) 엔티티는 성적표 추천에 절대 들어가지 않습니다(테스트).

---

## 3. 첫 화면에서 하는 일

1. **히어로 결론 한 줄**: 이번 주 AI가 이름을 올린 46편(최근 4주 top10 54편 중 0/6 8편 제외) 중 오늘(12-29 화) 서울에서 실제 회차가 확인된 곳은 **16편**(전국 18편). 기준일이 KST 오늘로 자동 계산됐음을 명시합니다.
2. **AI 헛추천 성적표**: 오늘 기준 AI 6곳 순위·총점·스택 바(관람 가능/휴연/예정·종료/일정 미확인) + 날짜 칩.
3. **필터 칩**: 날짜(오늘·어제·이번 주말·공휴일) × 지역(전국+17개 시도) × 장르(전체+6). **칩마다 실제 편수(`N편`)**, 0편 칩은 비활성. 칩을 누르면 `/date/{날짜}/{지역}/{장르}/`로 이동해 **그 날 회차가 있는 이번 주 AI 추천 공연**만 남습니다(빈 조합 페이지는 `noindex,follow` + sitemap 제외).
4. **티켓(절취선 스텁)**: 공연명·공연장·런타임·가격·`오늘 19:30` 같은 그 날 회차·공휴일 `HOL 회차` 표시·상태 도장 · `출처: GenRank.com · 2026-53주(2026-12-27 측정) · 이번 주 AI 6곳 중 5곳 · 최근 4주 24편 중 21편` · 질문 링크. 티켓을 누르면 **커튼 오버레이**로 상세가 열립니다(JS 없이도 `/show/{id}/`).
5. **이번 주 AI 추천에서 뺀 무대**: 최근 4주 누적 순위에는 있지만 이번 주 AI 답변 0/6곳인 공연(12-29 서울 3편) — `이번 주 AI 0/6곳` 도장과 함께 별도 구역에만 표시.
6. **시간표 미확인** · **AI가 놓친 이 날의 무대** · **KOPIS 일정 미확인 28편**(검색 링크·사유 태그) · **이번 주 숫자 다섯 가지**(각 수치 + 계산식 + 출처 링크) · 질문 6개 · 카테고리 순위.

### 상세 페이지 (`/show/{id}/`)
- 왼쪽: 공연장·기간·**공연시간(요일 + 공휴일 HOL 회차)**·런타임·관람연령·가격(`pcseguidance` 원문)·출연·제작·줄거리·**예매처 버튼(실제 `relateurl`)**·**캘린더 저장(.ics)**·공유·이번 주 날짜별 회차 표·같은 공연장 공연.
- 오른쪽 **왜 AI가 이 공연을 불렀나**: 이번 주 AI 몇 곳이 이름을 올렸나(AI별 ✓/–)·질문 순위·최근 4주 언급·AI 답변 원문 발췌·GenRank.com 질문/엔티티 직접 링크. 0/6 누적 전용 공연은 “이번 주 AI 추천 목록에 넣지 않습니다” 배너가 뜹니다.

---

## 4. 쓰는 GenRank.com API v2 경로 (실측)

**호출 코드는 `src/lib/genrank.py`의 `GenRankClient`에 모여 있습니다.** `scripts/fetch_data.py` `fetch_genrank()`가 아래 6개 메서드를 호출합니다.

| 경로 | `src/lib/genrank.py` 메서드 | 쓰는 곳 | 화면에서 |
|---|---|---|---|
| `GET /runs?weeks=3` | `runs()` · `latest_completed_week()` | 완료된 최신 측정 주·방법론 버전 확인 (새 주 completed → 다음 수집·빌드가 새 주로 갱신) | `2026-53주 (2026-12-27 측정) · 방법론 v7.3` |
| `GET /categories/{key}/questions` | `category_questions(key)` | 추적 질문 목록(6개) | 질문 페이지 6개 |
| `GET /questions/results?slugs=…` | `question_results(slugs)` | 이번 주 AI별 응답(답변 상태·엔티티·`mentioned_by_ids`·발췌) | **이번 주 AI 추천(0/6 분리)** · AI별 언급·첫 선택 · **성적표** · 발췌 인용 |
| `GET /questions/{slug}/history?weeks=4` | `question_history(slug)` | 최근 4주 언급 편수(cells)·추이 | `최근 4주 24편 중 21편`, 스파크라인 |
| `GET /categories/{key}/rankings?limit=10` | `category_rankings(key)` | 카테고리 순위(점수·이전 순위) | `/category/{key}/` |
| `GET /categories/{key}/matrix?limit=15` | `category_matrix(key)` | 최근 4주 AI 모델별 언급 횟수 | `/category/{key}/` 히트맵 표 |

- 클라이언트(`src/lib/genrank.py`): `Authorization: Bearer $GENRANK_API_KEY`(환경변수만), `language=ko`, `ETag` → `If-None-Match` 캐시(`.cache/http`, 304면 기존 본문 재사용), `429/503`은 `Retry-After`만큼 대기 후 1회 재시도, 실패 시 직전 캐시 응답 스냅샷 폴백. 호출 기록은 `reports/fetch_log.jsonl`(남은 호출 헤더 포함).
- 호출 경로·헤더·`latest_completed_week()`는 단위 테스트 `GenRankClientTest`가 검증합니다.
- 원문 링크: 질문 `https://www.genrank.com/ko-kr/q/{slug}`, 엔티티 `https://www.genrank.com/ko-kr/e/{slug}`, 카테고리 `https://www.genrank.com/ko-kr/c/{key}`.

## 5. 쓰는 KOPIS OpenAPI 경로 (실측)

| 경로 | 쓰는 곳 | 화면에서 |
|---|---|---|
| `GET /pblprfr?stdate=YYYYMMDD&eddate=…&cpage&rows=100` | 오늘-7일 ~ 오늘+45일 공연 목록 전체 페이지(2,068건) | 공연명·기간·공연장·지역·장르 |
| `GET /pblprfr/{mt20id}` | 매칭 공연 + 오늘 공연 중 + 이번 주 시작 공연 상세(520건) | 가격(`pcseguidance`)·공연시간(`dtguidance`)·런타임·연령·출연·줄거리·예매처(`relates`) |
| `GET /prfplc/{mt10id}` | 공연장 상세(369곳) | 주소·좌석수·수유실·주차·전화·홈페이지 |
| `GET /prffest?stdate=…&eddate=…` | 축제 목록에서 GenRank 엔티티와 이름이 맞는 축제 | 축제 매칭 |

- 상태 판정은 원문 `prfstate`와 별개로 **날짜 + `dtguidance` 회차(공휴일이면 `HOL` 우선)**로 다시 계산합니다: 기간 안+그 날 회차 있음 → **공연중**, 기간 안+회차 없음 → **휴연**, 시작 전 → **예정**, 종료 후 → **종료**, 기간 안+`dtguidance` 없음 → **시간표 미확인**, 이어지는 공연 없음 → **KOPIS 일정 미확인**.
- 가격은 `pcseguidance`의 최저가(원). `무료`는 0원, 문구 없음은 `가격 확인 필요`(평균에서 제외).
- 출처 표기: 모든 공연 정보 옆에 `공연 정보 출처: 공연예술통합전산망(KOPIS)` + 원문 링크(`relates`). “변경될 수 있으니 예매 전 예매처에서 다시 확인” 문구를 상세 페이지에 둡니다.

## 6. 검증 결과 (2026-12-29 KST 빌드 실측)

| 점검 | 결과 | 기록 |
|---|---|---|
| 단위 테스트 | **33개 전부 통과** — 날짜 KST 자동·HOL 파싱·시간표 미확인·0/6 미혼입(전 날짜·전 공연)·성적표 합계·빈 조합 noindex·비밀키 0건 | `tests/test_lib.py` · `python3 -m unittest discover -s tests -v` |
| 빌드 | 성공 · HTML **1,826쪽** · **noindex 806쪽**(0편 날짜 조합) · sitemap **1,019** · OG 958 · .ics 1,517 | `reports/build_report.json` |
| 레이아웃 | 폭 320·360·390·430·1280 × 8개 대표 페이지(홈·날짜·질문·방법·**성적표**·지역·장르·카테고리) **가로 넘침 0건** · 터치 44px 미달 0 | `reports/layout_report.json` |
| 정적 SEO | title/description/canonical/og:image 누락 0 · 내부 링크 깨짐 0 · **noindex 예상 밖 0 · noindex가 sitemap에 들어간 경우 0** · 비밀값 패턴 0 | `reports/site_check.json` |
| 스크린샷 | 로컬 26장 + **라이브 6장** `docs/screenshots/` (홈 데스크톱·성적표·커튼·모바일 홈·모바일 성적표·모바일 커튼) | `reports/screenshots.json` |
| 시연 영상 | **58.9초** · 1280×720 · H.264 yuv420p 30fps · 2.81MB · `+faststart` · 한국어 자막 8단계 · 콘택트시트 12프레임 | `downloads/GenRank-개발트랙/이번주무대_v2_시연영상_60초.mp4` · `reports/demo_video.json` · `scripts/demo_video.py` |

### 테스트가 강제하는 것 (요약)
- `test_today_is_kst_auto`: `SITE_TODAY` 없이 빌드 시점 KST 오늘 자동 계산 · 주간 창 밖 보정
- `test_holiday_schedule_overrides_weekday`: 성탄절·신정 `HOL` 회차 우선, `HOL(16:00)`만 있는 공연은 공휴일에만 공연
- `test_time_unknown_is_separate_state`: `dtguidance` 없는 14편은 `시간표 미확인(04)`, 공연중 목록에서 제외
- `test_this_week_mentions_separate_from_4week_ranking`: 모든 날짜에서 `is_ai` 공연은 이번 주 언급 엔티티만 가짐 · 연극라면 등 0/6은 누적 전용 구역에만
- `test_scorecard_sums_and_ranking`: 추천 = 관람 가능+휴연+예정+종료+미확인 · 총점 = 관람 가능 ÷ 검증 · 합계 46/52 = 88.5 · 0/6 엔티티 미포함
- `test_empty_combos_noindex_and_sitemap_excluded`: 882개 조합 전수 — 0편 페이지 `noindex,follow` + sitemap 제외, 결과 페이지는 index + sitemap 포함
- `test_no_secret_leaks_anywhere`: 저장소 전체 + dist HTML 전수에서 `grk_…`·`KOPIS_SERVICE_KEY=`·`GENRANK_API_KEY=` 0건

---

## 7. 로컬 실행 · 갱신

```bash
cd /workspace/projects/this-week-stage
pip install -r requirements.txt            # Jinja2 · Pillow · fonttools · brotli
python3 scripts/build.py                   # dist/ 생성 (약 60~90초)
python3 scripts/subset_fonts.py && python3 scripts/build.py   # 새 글자 추가 시
python3 -m unittest discover -s tests -v
python3 scripts/accuracy_report.py         # docs/accuracy.md 재생성
python3 scripts/verify.py                  # (Chromium) 레이아웃·SEO·비밀값 점검
LD_LIBRARY_PATH=… python3 scripts/screenshot.py                  # 로컬 스크린샷
LD_LIBRARY_PATH=… python3 scripts/screenshot.py --base https://this-week-stage.vercel.app --tag live  # 라이브 스크린샷
python3 -m http.server 4173 -d dist        # http://127.0.0.1:4173/
```

- 노드·번들러 없음. 데이터 스냅샷(`data/*/live.json`)이 저장소에 있어 **API 키 없이도 빌드·열람** 가능합니다.
- **기준일은 자동**: `src/lib/kst.py`가 빌드 순간의 KST 오늘을 계산합니다(`data/site.json`에 고정 날짜 없음). 재현·테스트용으로만 `SITE_TODAY=2026-12-29 python3 scripts/build.py`처럼 덮어쓸 수 있습니다. 주간 창(`date_window`) 밖 날짜면 창 안 경계로 보정하고 상단에 `스냅샷 주간 밖 · 창 안 날짜로 표시` 도장을 띄웁니다.
- 데이터 갱신: `python3 scripts/fetch_data.py --all` (키는 환경변수로만)
  - `GENRANK_API_KEY` — GenRank.com Data 라이선스 동의 후 발급. 수집 스크립트만 읽고 화면·클라이언트·로그·저장소에 남기지 않습니다.
  - `KOPIS_SERVICE_KEY` — 공공데이터포털/KOPIS OpenAPI 활용신청. 일 1,000회 한도 안에서 상세 520 + 공연장 369 + 목록 21회.
  - 키가 없거나 수집 실패 시 직전 `live.json` 유지, 없으면 `seed_demo_data.py` 데모 픽스처 + 상단 도장(실측인 척하지 않음). 지금 저장소의 `live.json`은 둘 다 실측입니다.

### 폴더 구조

```
this-week-stage/
├── scripts/
│   ├── fetch_data.py         # GenRank API v2 + KOPIS OpenAPI 수집 → data/*/live.json (키는 env로만)
│   ├── build.py              # SSG: HTML 1,826 · noindex 806 · sitemap 1,019 · OG 958 · .ics 1,517
│   ├── subset_fonts.py       # dist HTML에 쓰인 글자만 woff2 서브셋
│   ├── screenshot.py         # Playwright 스크린샷 (--base 라이브 · --tag live)
│   ├── verify.py             # 320~1280 넘침·터치 44px·SEO/noindex/sitemap·비밀값 점검
│   ├── accuracy_report.py    # docs/accuracy.md 재생성
│   ├── demo_video.py         # 60초 시연 영상 — 라이브 실제 조작 녹화 + 자막 + MP4(+faststart) + 콘택트시트
│   └── seed_demo_data.py     # 키 없이 미리보기용 데모 픽스처 (라이브 있으면 안 씀)
├── src/
│   ├── lib/genrank.py        # ★ GenRank.com API v2 클라이언트 — 6개 경로 호출·ETag/재시도/스냅샷 폴백·키는 env만
│   ├── lib/data.py           # 스냅샷 로더 · 매칭 · 이번 주/4주 분리 · HOL · 시간표 미확인 · 필터
│   ├── lib/kst.py            # KST 오늘 자동 계산 · 대한민국 공휴일 표
│   ├── lib/findings.py       # 발견 수치 + compute_scorecard(성적표)
│   ├── lib/links.py          # KOPIS·네이버 공식 검색 URL
│   ├── lib/naming.py         # 이름 정규화/별칭 매칭(퍼지 금지, alias_only)
│   ├── lib/textclean.py      # AI 답변 발췌 정리
│   ├── lib/ics.py · og.py    # .ics · 1200×630 OG 이미지
│   ├── templates/            # base, index, scorecard, show, question, category, genre, region, venue, how, 404, _macros
│   └── static/               # styles.css(종이·먹·무대 레드 에디토리얼) · app.js(커튼 오버레이) · fonts
├── data/
│   ├── genrank/live.json     # GenRank.com API v2 스냅샷 (2026-53주)
│   ├── kopis/live.json       # KOPIS 스냅샷 (공연 534편 · 공연장 369곳)
│   ├── aliases.csv           # 사람이 승인한 이름 별칭 (alias / alias_only)
│   └── site.json             # 주간 창·지역·장르·base_url (today 없음 — 자동 계산)
├── docs/
│   ├── accuracy.md           # 매칭 26/54 · 0/6 8편 · 일정 미확인 28편 · 성적표 (검수 기록)
│   └── screenshots/          # 라이브 스크린샷 6장 (README 임베드)
├── reports/                  # build_report · layout_report · site_check · screenshots · fetch_log
├── tests/test_lib.py         # unittest 33개 (GenRankClientTest 포함)
├── EVIDENCE.md               # ★ 제출 증거 — 심사 항목별 코드·화면·검증 위치
├── vercel.json               # buildCommand=python3 scripts/build.py · outputDirectory=dist
└── LICENSE (MIT)
```

### 라우트와 SEO

| 라우트 | 쪽수 | 내용 |
|---|---:|---|
| `/` | 1 | 오늘 · 서울 · 전체 홈 (결론 히어로 + AI 헛추천 성적표 + 필터 + 티켓) |
| `/scorecard/` · `/scorecard/{날짜}/` | 7 | AI 헛추천 성적표(오늘 + 주간 6일 재계산) · 질문별 매트릭스 · 헛추천 목록 |
| `/date/{YYYY-MM-DD}/{region}/{genre}/` | 882 | 그 날짜·지역·장르 필터. **이번 주 AI 추천 0편 806쪽은 `noindex,follow` + sitemap 제외**, 결과 있는 76쪽만 색인 |
| `/show/{mt20id}/` | 534 | 티켓 상세 · Event JSON-LD · .ics · HOL 회차 |
| `/venue/{id}/` | 369 | 공연장 정보와 이번 주 공연 |
| `/q/{slug}/` | 6 | GenRank 질문 순위 10(최근 4주) + 이번 주 AI + 오늘 무대 + 검색 링크 |
| `/category/{key}/` | 2 | GenRank 카테고리 순위 + AI별 언급 매트릭스 |
| `/genre/{slug}/` · `/region/{slug}/` | 6 · 17 | 장르·지역별 오늘 무대 |
| `/how/` | 1 | 계산식·공휴일 HOL·시간표 미확인·성적표 산식·noindex 기준 공개 |
| `/404.html`, `/robots.txt`, `/sitemap.xml` | | sitemap **1,019 URL** (빈 조합 제외) |
| `/og/{key}-{hash}.png` | 958 | 페이지별 1200×630 OG 이미지 |
| `/ics/{id}.ics` · `/ics/{id}-{date}.ics` | 1,517 | 캘린더 저장용 (KST, 장소 포함) |

---

## 8. 디자인 원칙 (공식 감점 요소 0)

- 종이 `#F4F1E8` · 먹 `#181611` · 보조 잉크 `#5D584D` · 헤어라인 `#D6CEBE` · **무대 레드 `#B3261E` 단 하나만 강조**(공연중 도장·예매 버튼·스텁·성적표 ‘관람 가능’ 막대). 그라데이션·그림자·유리 효과 없음.
- 성적표 스택 바는 **실측 비율 그대로**(관람 가능=레드 · 휴연=먹 · 예정·종료=중간 잉크 · 일정 미확인=헤어라인) — 숫자를 부풀리거나 축소하지 않습니다.
- 이모지 아이콘 없음 — 1px 선 SVG 아이콘(커튼·캘린더·공유·화살표·외부링크·닫기)만. 카드 격자·왼쪽 색띠 카드 없음(행 구분은 1px 헤어라인).
- 극장 프로그램북 감성: 명조 **Hahmlet** 제목, **Pretendard** 본문, **JetBrains Mono** 티켓 번호·측정 주·수치. 티켓 절취선은 점선 + 펀치 구멍 반원 + `No. 2026-53-PF302516` 스텁.
- “AI 기반 · 한눈에 · 인사이트 · 스마트한” 빈말 0건. 모든 문장은 숫자와 출처로 끝냅니다.
- 모션 최소: 커튼 오버레이(올라오며 열림)만, `prefers-reduced-motion`에서는 즉시 표시.
- 접근성: 본문 16px, 조작 요소 44px(터치), 칩 `aria-current`, 오버레이 `role=dialog` + 포커스 트랩 + Esc, `aria-label`, 키보드 포커스 링.

## 9. 심사 기준 대응표

| 기준 | 어디에 있나 |
|---|---|
| **독창성 + 데이터의 새 쓰임** | GenRank.com ‘이번 주 AI 답변’ × KOPIS ‘그 날 회차 + HOL + 가격 + 예매처’가 **둘 다 있어야만** 성립. **「AI 헛추천 성적표」**는 공연 목록이 아니라 AI 6곳을 채점하고 날짜마다 다시 계산 — 어느 한쪽 데이터만으로는 나오지 않음 |
| **첫 화면 1초 이해** | 히어로 결론 수치 + 바로 아래 성적표(관람 가능 46/52 = 88.5점) + 날짜·지역·장르 칩(편수 표시) |
| **핵심 인터랙션** | 티켓 클릭 → 커튼 오버레이 → 실제 공연 정보·예매 버튼·.ics·공유 + AI 근거(AI N곳·측정 주·GenRank 링크) · 날짜 칩 → 그 날 회차로 목록·성적표 재계산 |
| **공식 출처 규정** | 모든 데이터 블록에 `출처: GenRank.com` + `2026-53주 (2026-12-27 측정)` + `/ko-kr/q|e|c/…` 직접 링크. KOPIS 공연 정보 옆 `공연예술통합전산망(KOPIS)` |
| **공식 감점 요소 0%** | §8 |
| **SEO·안정성** | §6~7 · SSG 1,826쪽 · 빈 조합 806쪽 noindex+sitemap 제외 · 페이지별 title/desc/og:image/JSON-LD · KST 자동 기준일 · 환경변수 키 · ETag/304 · 429/503 재시도 |
| **README·증빙** | [`EVIDENCE.md`](EVIDENCE.md) + 이 문서 + `src/lib/genrank.py`(API 호출 코드) + `docs/accuracy.md` + `docs/screenshots/` + `reports/*.json` + `tests/test_lib.py` |

## 10. 출처·라이선스

- **출처: GenRank.com** — GenRank.com API v2 데이터(2026-53주, 2026-12-27 측정, 방법론 v7.3). Data 라이선스(Terms §3)에 따라 인용, 측정 주와 원문 링크를 함께 표시하며 재가중·변형하지 않습니다. GenRank.com의 후원·보증이 아닙니다.
- **공연 정보 출처: 공연예술통합전산망(KOPIS)** — 예술경영지원센터 OpenAPI. 일정·가격·예매처는 변경될 수 있으니 예매 전 예매처에서 재확인.
- 글꼴: Hahmlet · Pretendard · JetBrains Mono (SIL Open Font License 1.1). 코드: MIT (`LICENSE`).

## 11. 알려진 한계

- KOPIS는 등록 공연 중심이라 지자체 겨울 축제(화천 산천어축제 등)와 일부 소규모 공연은 목록에 없습니다 → **KOPIS 일정 미확인 28편**으로 정직하게 표시하고 KOPIS·네이버 검색 링크를 붙입니다(‘없는 공연’이 아님).
- KOPIS 공연시간표(`dtguidance`)가 없는 14편은 **시간표 미확인**으로 보류합니다(공연중·휴연 어느 쪽으로도 세지 않음).
- 공휴일은 `src/lib/kst.py`의 대한민국 공휴일 표(2025~2027, 이번 주간은 2026-12-25·2027-01-01) 기준으로 `HOL(...)` 회차를 적용합니다. 표에 없는 임시공휴일은 반영되지 않을 수 있습니다.
- ‘전남광주통합특별시’는 KOPIS 지역 표기대로 **광주·전남**으로 묶어 표시합니다.
- GenRank.com 질문 순위는 최근 4주 언급 분포 기반이라 주마다 흔들립니다 → 측정 주를 항상 함께 표시하고, 이번 주 AI 0/6 엔티티는 누적 순위 전용으로 분리합니다.
- 시연 영상(60초)은 `downloads/GenRank-개발트랙/이번주무대_v2_시연영상_60초.mp4`에 있으며 YouTube 업로드 URL 확보 후 GenRank 최종 제출 폼에 첨부합니다.
