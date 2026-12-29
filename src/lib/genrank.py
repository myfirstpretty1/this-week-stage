"""GenRank.com API v2 클라이언트 — 「이번 주 무대」가 쓰는 6개 경로를 모두 여기서 호출합니다.

GenRank.com Data 라이선스(Terms §3)에 따라 응답을 그대로 저장해 화면에 옮기고,
측정 주(2026-53주, 2026-12-27 측정)와 질문·엔티티·카테고리 원문 링크를 함께 표시합니다.
(출처: GenRank.com)

쓰는 경로 (모두 GET, `language=ko`, `Authorization: Bearer <GENRANK_API_KEY>`):

| 메서드 | 경로 | 화면에서 쓰는 곳 |
|---|---|---|
| `runs()` | `/runs?weeks=3` | 완료된 최신 측정 주·방법론 버전 확인. 새 주가 completed가 되면 그 주 스냅샷으로 다시 수집·빌드 |
| `category_questions(key)` | `/categories/{key}/questions` | 추적 질문 6개(질문 페이지 `/q/{slug}/`) |
| `question_results(slugs)` | `/questions/results?slugs=…` | AI 6곳의 이번 주 답변·엔티티·`mentioned_by_ids`·발췌 → 이번 주 AI 추천(0/6 분리)·「AI 헛추천 성적표」 |
| `question_history(slug)` | `/questions/{slug}/history?weeks=4` | 최근 4주 언급 추이(cells) · 질문 순위 10 |
| `category_rankings(key)` | `/categories/{key}/rankings?limit=10` | 카테고리 순위 `/category/{key}/` |
| `category_matrix(key)` | `/categories/{key}/matrix?limit=15` | 최근 4주 AI 모델별 언급 횟수 히트맵 |

동작 규칙
- 키는 환경변수 `GENRANK_API_KEY`에서만 읽습니다. URL·로그·저장소·화면에 키를 남기지 않습니다.
- 응답은 `ETag` → `If-None-Match` 캐시(`.cache/http`)로 304면 기존 본문을 재사용합니다(하루 호출 상한 절약).
- 429(RATE_LIMITED/QUOTA_EXCEEDED)·503(UNAVAILABLE)은 `Retry-After`(또는 본문 `retry_after_seconds`)만큼
  기다렸다가 한 번 다시 시도합니다. 그래도 실패하면 캐시된 직전 응답이 있으면 그것을 씁니다(스냅샷 폴백).
- 응답 헤더 `X-Quota-Remaining`·`X-Quota-Month-Remaining`을 `log()` 콜백으로 남겨 호출 잔량을 기록합니다.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

GENRANK_BASE = "https://www.genrank.com/api/v2"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / ".cache" / "http"

# 이 서비스가 추적하는 카테고리 2개
CATEGORY_KEYS = ("events-entertainment", "events-cultural")

# 직접 링크에 쓰는 GenRank.com 사람이 보는 주소(원문 출처)
QUESTION_URL = "https://www.genrank.com/ko-kr/q/{slug}"
ENTITY_URL = "https://www.genrank.com/ko-kr/e/{slug}"
CATEGORY_URL = "https://www.genrank.com/ko-kr/c/{key}"


class GenRankError(RuntimeError):
    """GenRank.com API가 2xx/304를 돌려주지 않았을 때(재시도·캐시 폴백 후에도)."""


class GenRankClient:
    """GenRank.com API v2 읽기 전용 클라이언트.

    사용:
        client = GenRankClient(os.environ["GENRANK_API_KEY"], log=log_entry)
        runs = client.runs(weeks=3)["runs"]
        week_start = client.latest_completed_week()["week_start"]
        questions = client.category_questions("events-entertainment", limit=200)["questions"]
        results = client.question_results(["entertainment-best-general-5"])["results"]
    """

    def __init__(self, api_key: str, *, cache_dir: Path | str = DEFAULT_CACHE_DIR,
                 force: bool = False, timeout: int = 45, max_retry: int = 1, log=None):
        if not api_key:
            raise ValueError("GENRANK_API_KEY가 비어 있습니다")
        self.api_key = api_key
        self.cache_dir = Path(cache_dir)
        self.force = force
        self.timeout = timeout
        self.max_retry = max_retry
        self.log = log or (lambda entry: None)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ HTTP + ETag
    def _cache_paths(self, url: str) -> tuple[Path, Path]:
        h = hashlib.sha1(url.encode()).hexdigest()
        return self.cache_dir / f"{h}.json", self.cache_dir / f"{h}.etag"

    def _http_get_json(self, url: str, headers: dict) -> tuple[int, dict, dict]:
        body_path, etag_path = self._cache_paths(url)
        use_etag = not self.force
        headers = dict(headers)
        headers.setdefault("Accept", "application/json")
        headers.setdefault("User-Agent", "this-week-stage/1.0 (+data collector)")
        if use_etag and etag_path.exists():
            headers["If-None-Match"] = etag_path.read_text(encoding="utf-8").strip()
        attempt = 0
        while True:
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    status = r.status
                    rh = {k.lower(): v for k, v in r.headers.items()}
                    raw = r.read()
                    if status == 304:
                        return 304, json.loads(body_path.read_text(encoding="utf-8")), rh
                    body = json.loads(raw.decode("utf-8"))
                    body_path.write_text(raw.decode("utf-8"), encoding="utf-8")
                    if rh.get("etag"):
                        etag_path.write_text(rh["etag"], encoding="utf-8")
                    return status, body, rh
            except urllib.error.HTTPError as e:
                rh = {k.lower(): v for k, v in (e.headers or {}).items()}
                if e.code == 304:
                    return 304, json.loads(body_path.read_text(encoding="utf-8")), rh
                raw = e.read().decode("utf-8", errors="replace")
                try:
                    body = json.loads(raw)
                except Exception:
                    body = {"error": raw[:300]}
                if e.code in (429, 503) and attempt < self.max_retry:
                    try:
                        wait = float(rh.get("retry-after") or body.get("retry_after_seconds") or 2)
                    except Exception:
                        wait = 2.0
                    wait = max(1.0, min(wait, 30.0))
                    self.log({"source": "genrank", "url": url, "status": e.code, "wait": wait,
                              "code": body.get("code"), "note": "Retry-After 대기 후 1회 재시도"})
                    time.sleep(wait + 0.5)
                    attempt += 1
                    continue
                # 스냅샷 폴백: 직전 성공 응답이 있으면 그것을 쓴다
                if body_path.exists():
                    self.log({"source": "genrank", "url": url, "status": e.code,
                              "code": body.get("code"), "note": "실패 → 캐시된 응답 사용"})
                    return e.code, json.loads(body_path.read_text(encoding="utf-8")), rh
                raise GenRankError(f"GenRank API {e.code} {body.get('code', '')}: {url}") from e

    # ------------------------------------------------------------ 핵심 get
    def get(self, path: str, **params) -> tuple[int, dict, dict]:
        """`GET https://www.genrank.com/api/v2{path}` (language=ko 기본, ETag/재시도/폴백 포함)."""
        params.setdefault("language", "ko")
        url = f"{GENRANK_BASE}{path}?{urllib.parse.urlencode(params)}"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        status, body, rh = self._http_get_json(url, headers)
        quota = rh.get("x-quota-remaining")
        if quota is not None:
            self.log({"source": "genrank", "path": path, "status": status,
                      "quota_remaining": quota,
                      "month_remaining": rh.get("x-quota-month-remaining")})
        return status, body, rh

    # ------------------------------------------------------------ 엔드포인트 6개
    def runs(self, weeks: int = 3) -> dict:
        """GET /runs — 주별 측정 상태. completed인 national run 중 가장 최근 주를 고른다."""
        return self.get("/runs", weeks=weeks)[1]

    def latest_completed_week(self) -> dict:
        """새 측정 주 감지: /runs에서 완료된 national 런 중 최신 주를 돌려준다."""
        runs = self.runs(weeks=3).get("runs", [])
        completed = [r for r in runs if r.get("status") == "completed" and r.get("scope") == "national"]
        latest = max(completed, key=lambda r: r["week_start"]) if completed else None
        if not latest:
            raise RuntimeError("완료된 national run을 찾지 못했습니다")
        return latest

    def category_questions(self, key: str, *, limit: int = 200) -> dict:
        """GET /categories/{key}/questions — 카테고리(와 하위)의 질문 목록."""
        return self.get(f"/categories/{key}/questions", limit=limit)[1]

    def question_results(self, slugs: list[str]) -> dict:
        """GET /questions/results?slugs=… — 여러 질문의 최신 응답(질문 수만큼 일일 쿼터 차감)."""
        return self.get("/questions/results", slugs=",".join(slugs))[1]

    def question_history(self, slug: str, *, weeks: int = 4) -> dict:
        """GET /questions/{slug}/history — 질문별 최근 N주 순위·언급 history."""
        return self.get(f"/questions/{slug}/history", weeks=weeks)[1]

    def category_rankings(self, key: str, *, limit: int = 10) -> dict:
        """GET /categories/{key}/rankings — 카테고리 최신 에디션 순위."""
        return self.get(f"/categories/{key}/rankings", limit=limit)[1]

    def category_matrix(self, key: str, *, limit: int = 15) -> dict:
        """GET /categories/{key}/matrix — 최근 4주 AI 모델별 언급/시도 행렬."""
        return self.get(f"/categories/{key}/matrix", limit=limit)[1]
