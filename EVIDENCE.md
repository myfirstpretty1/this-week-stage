# 제출 증거 — 「이번 주 무대」 (GenRank.com 개발 트랙)

> 제출 커밋 하나만 열어도 심사 항목 8개(독창성·데이터의 새 쓰임·사용자와 문제·핵심 기능·디자인과 만듦새·검색 노출·GenRank.com 연결·안정성)의 근거를 바로 확인할 수 있게 정리한 문서입니다.
> 라이브: https://this-week-stage.vercel.app/ · 저장소: https://github.com/myfirstpretty1/this-week-stage · 시연 영상(60초): https://youtu.be/TtR5lS1Cqtc
> 기준일: 2026-12-29(화) KST · GenRank.com 2026-53주(2026-12-27 측정, 방법론 v7.3) · 출처: GenRank.com / 공연 정보 출처: 공연예술통합전산망(KOPIS)

---

## 1. 한 문장

AI 6곳이 이번 주 GenRank.com 질문 답변에서 부른 공연 46편을 **KOPIS 공연예술통합전산망 OpenAPI**의 그 날 실제 회차(공휴일 `HOL` 포함)·가격·예매처와 이어 붙여, **AI 6곳을 채점하는 「AI 헛추천 성적표」(오늘 합계 46/52 = 88.5점)**와 **오늘 진짜 무대에 올라 있는 공연 16편(서울)**을 한 화면에 보여 주는 정적 웹서비스.

---

## 2. GenRank.com API를 씁니다 — 호출 코드 전부

**호출 코드는 `src/lib/genrank.py` 클래스 `GenRankClient` 하나에 모여 있습니다.** 수집 스크립트 `scripts/fetch_data.py`의 `fetch_genrank()`가 이 클라이언트의 6개 메서드를 호출해 스냅샷(`data/genrank/live.json`)을 만들고, `scripts/build.py`가 그 스냅샷으로 모든 화면 수치를 계산합니다.

| 메서드 (`src/lib/genrank.py`) | GenRank.com API v2 경로 | 응답을 어디에 쓰나 |
|---|---|---|
| `runs(weeks=3)` · `latest_completed_week()` | `GET /runs?weeks=3` | 완료된 최신 측정 주·방법론 버전 확인. 새 주가 `completed`가 되면 그 주가 최신이 되어 다시 수집·빌드할 때 화면 전체가 새 주로 갱신 |
| `category_questions(key)` | `GET /categories/{key}/questions?limit=200` | 추적 질문 6개(엔터테인먼트 4 · 문화 2) → 질문 페이지 `/q/{slug}/` |
| `question_results(slugs)` | `GET /questions/results?slugs=…` | AI 6곳의 이번 주 답변·엔티티·`mentioned_by_ids`·원문 발췌 → **이번 주 AI 추천 46편(0/6곳 8편 분리)** · 「AI 헛추천 성적표」 · AI별 언급 |
| `question_history(slug)` | `GET /questions/{slug}/history?weeks=4` | 최근 4주 언급 추이(cells)·질문 순위 10 |
| `category_rankings(key)` | `GET /categories/{key}/rankings?limit=10` | 카테고리 순위 `/category/{key}/` |
| `category_matrix(key)` | `GET /categories/{key}/matrix?limit=15` | 최근 4주 AI 모델별 언급 횟수 히트맵 |

실제 호출 코드(발췌 — 전체는 `src/lib/genrank.py`):

```python
GENRANK_BASE = "https://www.genrank.com/api/v2"

class GenRankClient:
    def get(self, path: str, **params) -> tuple[int, dict, dict]:
        """`GET https://www.genrank.com/api/v2{path}` (language=ko 기본, ETag/재시도/폴백 포함)."""
        params.setdefault("language", "ko")
        url = f"{GENRANK_BASE}{path}?{urllib.parse.urlencode(params)}"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        status, body, rh = self._http_get_json(url, headers)
        ...
    def runs(self, weeks: int = 3) -> dict:
        return self.get("/runs", weeks=weeks)[1]
    def category_questions(self, key: str, *, limit: int = 200) -> dict:
        return self.get(f"/categories/{key}/questions", limit=limit)[1]
    def question_results(self, slugs: list[str]) -> dict:
        return self.get("/questions/results", slugs=",".join(slugs))[1]
    def question_history(self, slug: str, *, weeks: int = 4) -> dict:
        return self.get(f"/questions/{slug}/history", weeks=weeks)[1]
    def category_rankings(self, key: str, *, limit: int = 10) -> dict:
        return self.get(f"/categories/{key}/rankings", limit=limit)[1]
    def category_matrix(self, key: str, *, limit: int = 15) -> dict:
        return self.get(f"/categories/{key}/matrix", limit=limit)[1]
```

`scripts/fetch_data.py`의 `fetch_genrank()`는 이렇게 부릅니다:

```python
client = GenRankClient(api_key, force=force, log=log_entry)
runs = client.runs(weeks=3).get("runs", [])          # GET /runs?weeks=3
latest = client.latest_completed_week()              # 완료된 national run 중 최신 주
body = client.category_questions(key, limit=200)     # GET /categories/{key}/questions
body = client.question_results([t[0] for t in chunk])  # GET /questions/results?slugs=…
histories[slug] = client.question_history(slug, weeks=4)   # GET /questions/{slug}/history
rank_body = client.category_rankings(key, limit=10)  # GET /categories/{key}/rankings
matrix_body = client.category_matrix(key, limit=15)  # GET /categories/{key}/matrix
```

- API 키는 환경변수 `GENRANK_API_KEY`에서만 읽습니다(`scripts/fetch_data.py` `main()`). `src/lib/genrank.py`는 키를 로그·URL·화면에 남기지 않고, 저장소 전체에 `grk_` 문자열 0건은 단위 테스트 `test_no_secret_leaks_anywhere`가 강제합니다.
- 단위 테스트 `GenRankClientTest`가 위 6개 경로·`language=ko`·`Authorization: Bearer` 헤더·`latest_completed_week()`의 `running` 제외를 검증합니다(`python3 -m unittest discover -s tests -v`, 33개 통과).

---

## 3. 데이터의 새 쓰임 — GenRank.com × KOPIS 교차검증

| 단계 | 코드 | 결과 (2026-12-29 빌드) |
|---|---|---|
| GenRank.com 질문 6개 top10 수집 | `src/lib/genrank.py` → `scripts/fetch_data.py` | 60행 → 중복 제거 고유 **54편** |
| 이번 주 답변 언급 여부(`mentioned_by_ids` ≥ 1)와 4주 누적 순위 분리 | `src/lib/data.py` (`is_this_week`, `ai_mentioned_max`) | 이번 주 AI 추천 **46편** + 누적 전용 0/6 **8편**(별도 구역에만 표시) |
| KOPIS 이름 잇기(별칭표 사람이 승인, 퍼지 금지) | `src/lib/naming.py` + `data/aliases.csv` | **26편 연결** / **28편 KOPIS 일정 미확인** |
| 그 날 회차 판정 — 요일별 `dtguidance` + 공휴일 `HOL(...)` | `src/lib/data.py` `parse_schedule` · `src/lib/kst.py` | 오늘 서울 **16편**(전국 18편) · 2027-01-01 신정 `HOL` 회차 **19편** |
| AI 6곳 채점 「AI 헛추천 성적표」 | `src/lib/findings.py` `compute_scorecard` | 관람 가능 46 / 일정 확인 52 = **88.5점** (네이버 AI 브리핑·ChatGPT 100.0 … 구글 AI 개요 80.0) |
| 이 서비스가 아니면 알 수 없는 수치 | `src/lib/findings.py` `compute_findings` · `docs/accuracy.md` | AI가 한 번도 부르지 않은 오늘의 공연 전국 **181편**(서울 133편) · 평균 시작가 **64,778원** |

---

## 4. 핵심 기능 — 첫 화면에서 바로 쓰고 이어서 행동

| 기능 | 코드·템플릿 | 확인 방법 |
|---|---|---|
| 날짜(7일)×지역(18)×장르(7) 칩 → `/date/{날짜}/{지역}/{장르}/` 882쪽, 칩마다 편수(N편), 0편 칩 비활성 | `scripts/build.py` · `src/templates/index.html` | 라이브 첫 화면 칩 클릭 → 주소·결과·성적표 재계산 |
| 티켓 클릭 → 커튼 오버레이(공연 정보 + AI 근거) | `src/static/app.js`(`role=dialog`·포커스 트랩·Esc) · `src/templates/show.html` | `/show/PF220426/` |
| **예매처 버튼** — KOPIS `relates`의 실제 예매처 URL(`primary_booking.url`) | `src/templates/show.html` (`예매처 열기`, `booking-links`) | 공연 상세 오른쪽/위 버튼 |
| **캘린더 저장 `.ics`** — 공연별·날짜별 1,517개 | `src/lib/ics.py` `build_ics` · `src/templates/show.html` | `/ics/{id}.ics`, `/ics/{id}-{date}.ics` |
| AI별 성적표 `/scorecard/`·`/scorecard/{날짜}/` 7일치 재계산 | `src/lib/findings.py` `compute_scorecard` · `src/templates/scorecard.html` | `/scorecard/` |
| 공유·GenRank.com 원문 링크(질문·엔티티·카테고리) | `src/templates/_macros.html` · `src/lib/data.py`의 `genrank_url` | `/q/{slug}/`, `/show/{id}/` 근거 패널 |

---

## 5. 디자인과 만듦새 — 토큰·화면·검증

- **색 토큰**(`src/static/styles.css`): 종이 `#F4F1E8` · 먹 `#181611` · 보조 잉크 `#5D584D` · 헤어라인 `#D6CEBE` · **무대 레드 `#B3261E` 하나만 강조**. 그라데이션·그림자·유리 효과·둥근 카드·이모지 아이콘 없음(1px 선 SVG 아이콘만).

  ```css
  :root {
    --paper: #F4F1E8;  --paper-2: #ECE7D8;
    --ink: #181611;    --ink-2: #5D584D;   --ink-3: #8A8475;
    --rule: #D6CEBE;   --red: #B3261E;     --red-deep: #8E1D17;
    --serif: 'Hahmlet', …;  --sans: 'Pretendard', …;  --mono: 'JetBrains Mono', …;
    --wrap: 1140px;  --pad: 24px;
  }
  ```

- **글꼴**: Hahmlet(명조 제목) + Pretendard(본문) + JetBrains Mono(티켓 번호·측정 주·수치), SIL OFL 1.1.
- **화면 캡처 6장**(저장소 `docs/screenshots/`, 라이브 `this-week-stage.vercel.app` 직접 촬영):

  | 데스크톱 홈 1280 | AI 헛추천 성적표 1280 |
  |---|---|
  | ![홈 데스크톱](docs/screenshots/home-desktop-1280.png) | ![성적표](docs/screenshots/scorecard-desktop-1280.png) |
  | **티켓 커튼 오버레이 1280** | **모바일 홈 390** |
  | ![커튼](docs/screenshots/curtain-desktop-1280.png) | ![모바일 홈](docs/screenshots/home-mobile-390.png) |
  | **모바일 성적표 390** | **모바일 커튼 390** |
  | ![모바일 성적표](docs/screenshots/scorecard-mobile-390.png) | ![모바일 커튼](docs/screenshots/curtain-mobile-390.png) |

  - 파일 경로: `docs/screenshots/home-desktop-1280.png` · `scorecard-desktop-1280.png` · `curtain-desktop-1280.png` · `home-mobile-390.png` · `scorecard-mobile-390.png` · `curtain-mobile-390.png`
- **레이아웃 검증**(`reports/layout_report.json`): 폭 320·360·390·430·1280 × 대표 8쪽에서 **가로 넘침 0건**, 터치 대상 44px 미만 0건.

---

## 6. 검색 노출 — 정적 생성 + 페이지별 메타 + noindex 규칙

- **정적 생성(SSG)**: `scripts/build.py` → `dist/` HTML **1,826쪽**(Node 없이 Python+Jinja2). 첫 HTML에 본문이 그대로 들어 있음.
- **페이지별 title·meta description·canonical·og:image**: `src/templates/base.html` 7~18행 (`{{ page.description }}`, `{{ page.og_image }}`) · `scripts/build.py`의 `render(...)`가 쪽마다 지정 · og:image 958장(`src/lib/og.py`, 1200×630) · JSON-LD Event.
- **주소 구조**: `/show/{id}/` 534 · `/venue/{id}/` 369 · `/date/{날짜}/{지역}/{장르}/` 882 · `/scorecard/{날짜}/` 7 · `/q/{slug}/` 6 · `/category/{key}/` 2 · `/genre/{slug}/` 6 · `/region/{slug}/` 17 · `/how/` 1.
- **빈 조합 정직 처리**: 이번 주 AI 추천 0편인 날짜 조합 806쪽은 `<meta name="robots" content="noindex,follow">` + `sitemap.xml` 제외 → sitemap **1,019 URL**, robots.txt 전체 허용. 단위 테스트 `test_empty_combos_noindex_and_sitemap_excluded`가 882개 조합 전수 검증.

---

## 7. GenRank.com 연결 — 측정 주·원문 링크·갱신

- 수치 옆에 항상 **`2026-53주 (2026-12-27 측정) · 방법론 v7.3 · 출처: GenRank.com`** (`src/templates/_macros.html`, `base.html` 바닥글).
- 질문 `/ko-kr/q/{slug}` · 엔티티 `/ko-kr/e/{slug}` · 카테고리 `/ko-kr/c/{key}` 직접 링크(`src/lib/genrank.py`의 `QUESTION_URL`·`ENTITY_URL`·`CATEGORY_URL`, `src/lib/data.py`의 `genrank_url`).
- **새 주 갱신**: `GenRankClient.runs(weeks=3)` + `latest_completed_week()`가 완료된 최신 주를 고르고, `scripts/build.py`는 `data/genrank/live.json`의 `week_start`·`methodology_version`으로 화면의 모든 측정 주 표기를 다시 씁니다. `scripts/build.py`의 기준일도 빌드 순간의 KST 오늘(`src/lib/kst.py` `resolve_today`)을 자동 계산합니다.

---

## 8. 안정성 — 키 비노출·오류 안내·폴백

- **API 키**: 환경변수만(`scripts/fetch_data.py` `main()`의 `os.environ.get("GENRANK_API_KEY")`), `.env.example`은 빈 값, 저장소·dist HTML 전수 검사 0건(`reports/site_check.json` `secret_pattern_hits: []`, 단위 테스트 `test_no_secret_leaks_anywhere`).
- **오류·느린 응답 처리 코드**:
  - `src/lib/genrank.py` `_http_get_json`: `429`/`503`은 `Retry-After`(또는 `retry_after_seconds`)만큼 대기 후 1회 재시도, 그래도 실패하면 직전 캐시 응답으로 폴백 → `reports/fetch_log.jsonl`에 사유 기록.
  - `scripts/fetch_data.py` `main()`: 수집 실패 시 `rc=1` + 로그, KOPIS 실패는 `data/kopis/error.json`에 사유 저장, 직전 `data/kopis/live.json` 유지.
  - `src/lib/data.py` `_latest_json`: `live.json`(API 수집) 우선, 없으면 데모 스냅샷(실측인 척하지 않음, 화면 도장 표시).
  - **빈 결과**: `src/lib/data.py` `nearest_dates()`가 같은 지역·장르에서 가장 가까운 날짜를 제안(`src/templates/index.html` "가까운 날짜로 보기"), 0편 칩 비활성.
  - 화면 안내: `/how/` "오류·빠른 응답·스냅샷 폴백" 절(`src/templates/how.html`), 스냅샷 주간 밖이면 `스냅샷 주간 밖 · 창 안 날짜로 표시` 도장(`base.html`).
- **README**: 무엇인지·실행 방법·쓴 GenRank.com API 경로 6개·KOPIS 경로 4개를 §4·§5에 모두 적음.

---

## 9. 실행 방법

```bash
pip install -r requirements.txt
python3 scripts/build.py                 # 스냅샷(data/*/live.json)만으로 dist/ 1,826쪽 생성 — API 키 없이도 열림
python3 -m http.server 4173 -d dist      # http://127.0.0.1:4173/
python3 -m unittest discover -s tests -v # 33개 통과
# 데이터 새로 받기(키는 환경변수로만)
GENRANK_API_KEY=… KOPIS_SERVICE_KEY=… python3 scripts/fetch_data.py --all
```

---

## 10. 검증 기록 (2026-12-29 빌드)

| 점검 | 결과 | 파일 |
|---|---|---|
| 단위 테스트 | **33개 통과** (KST 자동 기준일·HOL·시간표 미확인·0/6 미혼입·성적표 합계·noindex·비밀값 0건 + GenRankClient 경로 6개·Authorization·latest_completed_week) | `tests/test_lib.py` |
| 빌드 | HTML 1,826 · noindex 806 · sitemap 1,019 · OG 958 · .ics 1,517 | `reports/build_report.json` |
| 정적 점검 | 깨진 내부 링크 0 · noindex 예상 밖 0 · sitemap에 noindex 0 · 비밀값 0 | `reports/site_check.json` |
| 레이아웃 | 320~1280 가로 넘침 0 · 터치 44px 미달 0 | `reports/layout_report.json` |
| 매칭 정확도 | 연결 26/54 · 일정 미확인 28 · 0/6 8편 분리 | `docs/accuracy.md` |
