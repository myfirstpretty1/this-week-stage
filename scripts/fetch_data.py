#!/usr/bin/env python3
"""GenRank.com API v2 · KOPIS 공연예술통합전산망 수집 스크립트.

- 키는 환경변수 `GENRANK_API_KEY`, `KOPIS_SERVICE_KEY`에서만 읽습니다(저장소·화면·로그에 남기지 않음).
- GenRank 응답은 ETag를 저장해 `If-None-Match` → 304면 기존 응답을 그대로 재사용합니다.
- 수집 결과는 `data/genrank/live.json`, `data/kopis/live.json`으로 정규화되어 저장되고,
  `src/lib/data.py`가 `live.json`을 데모 스냅샷보다 우선해서 읽습니다.
- KOPIS 키가 없으면 KOPIS는 데모 스냅샷(`data/kopis/demo_*.json`)을 그대로 두고, 화면은
  "KOPIS 연동 대기 · 데모 일정"으로 표시합니다. GenRank 실측값과 KOPIS 데모값은 섞지 않습니다.

사용:
  python3 scripts/fetch_data.py --all
  python3 scripts/fetch_data.py --genrank
  python3 scripts/fetch_data.py --kopis
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from lib.textclean import clean_excerpt  # noqa: E402

DATA = ROOT / "data"
CACHE = ROOT / ".cache"
CACHE_HTTP = CACHE / "http"
CACHE_KOPIS = CACHE / "kopis"
REPORTS = ROOT / "reports"
KST = timezone(timedelta(hours=9))

GENRANK_BASE = "https://www.genrank.com/api/v2"
KOPIS_BASE = "http://www.kopis.or.kr/openApi/restful"

# 추적할 GenRank 질문(카테고리 key, 장르 힌트).
TRACKED = [
    ("entertainment-best-general-5", "events-entertainment", "musical"),
    ("entertainment-best-general-7", "events-entertainment", "play"),
    ("entertainment-best-general-9", "events-entertainment", "family"),
    ("entertainment-best-general-4", "events-entertainment", "festival"),
    ("cultural-best-general-5", "events-cultural", "festival"),
    ("cultural-best-general", "events-cultural", "festival"),
]

MODEL_LABELS = {
    "openai/gpt-6-luna": ("ChatGPT", "OpenAI"),
    "serpapi/naver-ai-overview": ("네이버 AI 브리핑", "NAVER"),
    "anthropic/claude-haiku-5.5": ("Claude", "Anthropic"),
    "google/gemini-3.5-flash-lite": ("Gemini", "Google"),
    "serpapi/google-ai-overview": ("구글 AI 개요", "Google"),
    "serpapi/naver-ai-mode": ("네이버 AI탭", "NAVER"),
}

KOPIS_GENRE_NAME = {
    "뮤지컬": "musical", "연극": "play", "대중음악": "concert",
    "서양음악(클래식)": "classic", "한국음악(국악)": "classic",
    "복합": "festival", "축제": "festival",
    "서커스/마술": "etc", "무용(서양/한국무용)": "etc", "대중무용": "etc", "아동/가족": "etc",
}
AREA_MAP = {
    "서울특별시": "seoul", "서울": "seoul",
    "경기도": "gyeonggi", "경기": "gyeonggi",
    "인천광역시": "incheon", "인천": "incheon",
    "부산광역시": "busan", "부산": "busan",
    "대구광역시": "daegu", "대구": "daegu",
    "대전광역시": "daejeon", "대전": "daejeon",
    "광주광역시": "honam", "전라남도": "honam", "전남광주통합특별시": "honam", "광주": "honam", "전남": "honam",
    "강원특별자치도": "gangwon", "강원도": "gangwon", "강원": "gangwon",
    "충청북도": "chungbuk", "충북": "chungbuk",
    "충청남도": "chungnam", "충남": "chungnam",
    "세종특별자치시": "sejong", "세종": "sejong",
    "전북특별자치도": "jeonbuk", "전라북도": "jeonbuk", "전북": "jeonbuk",
    "경상북도": "gyeongbuk", "경북": "gyeongbuk",
    "경상남도": "gyeongnam", "경남": "gyeongnam",
    "울산광역시": "ulsan", "울산": "ulsan",
    "제주특별자치도": "jeju", "제주": "jeju",
}


# --------------------------------------------------------------------------- env/log
def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def log_entry(entry: dict) -> None:
    REPORTS.mkdir(exist_ok=True)
    entry = {"at": datetime.now(KST).isoformat(timespec="seconds"), **entry}
    with (REPORTS / "fetch_log.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- HTTP + ETag
def _cache_paths(url: str) -> tuple[Path, Path]:
    CACHE_HTTP.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(url.encode()).hexdigest()
    return CACHE_HTTP / f"{h}.json", CACHE_HTTP / f"{h}.etag"


def http_get_json(url: str, headers: dict | None = None, *, use_etag: bool = True,
                  fallback_cache: Path | None = None, max_retry: int = 1) -> tuple[int, dict, dict]:
    """JSON GET with ETag/If-None-Match + Retry-After handling. Returns (status, body, resp_headers)."""
    headers = dict(headers or {})
    body_path, etag_path = _cache_paths(url) if use_etag else (Path("/dev/null"), Path("/dev/null"))
    if use_etag and etag_path.exists():
        headers["If-None-Match"] = etag_path.read_text(encoding="utf-8").strip()
    headers.setdefault("Accept", "application/json")
    headers.setdefault("User-Agent", "this-week-stage/1.0 (+data collector)")
    attempt = 0
    while True:
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                status = r.status
                rh = {k.lower(): v for k, v in r.headers.items()}
                raw = r.read()
                if status == 304:
                    body = json.loads(body_path.read_text(encoding="utf-8"))
                    return 304, body, rh
                body = json.loads(raw.decode("utf-8"))
                if use_etag:
                    body_path.write_text(raw.decode("utf-8"), encoding="utf-8")
                    if rh.get("etag"):
                        etag_path.write_text(rh["etag"], encoding="utf-8")
                return status, body, rh
        except urllib.error.HTTPError as e:
            rh = {k.lower(): v for k, v in (e.headers or {}).items()}
            if e.code == 304:
                body = json.loads(body_path.read_text(encoding="utf-8"))
                return 304, body, rh
            raw = e.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw)
            except Exception:
                body = {"error": raw[:300]}
            if e.code in (429, 503) and attempt < max_retry:
                wait = 1.0
                try:
                    wait = float(rh.get("retry-after") or body.get("retry_after_seconds") or 2)
                except Exception:
                    wait = 2.0
                wait = max(1.0, min(wait, 30.0))
                log_entry({"source": "genrank", "url": url, "status": e.code, "wait": wait,
                           "code": body.get("code"), "note": "Retry-After 대기 후 1회 재시도"})
                time.sleep(wait + 0.5)
                attempt += 1
                continue
            if fallback_cache and fallback_cache.exists():
                log_entry({"source": "genrank", "url": url, "status": e.code,
                           "code": body.get("code"), "note": "실패 → 캐시된 응답 사용"})
                return e.code, json.loads(fallback_cache.read_text(encoding="utf-8")), rh
            raise


def extract_excerpt(text: str, names: list[str], max_len: int = 140) -> str:
    """응답 원문에서 이 작품 이름이 처음 나오는 문장 주변을 잘라 보여 준다.

    잘린 snippet의 날것 마크다운 링크·URL 조각은 `lib.textclean.clean_excerpt`로 정리한다
    (빌드 때 `src/lib/data.py`가 한 번 더 정리하므로 스냅샷이 그대로여도 화면은 깨끗하다).
    """
    if not text:
        return ""
    flat = re.sub(r"\s+", " ", text).strip()
    def clean(x: str) -> str:
        x = re.sub(r"[#*>`|]+", " ", x)
        return clean_excerpt(x)
    flat = clean(flat)
    for nm in sorted(names, key=len, reverse=True):
        key = nm.split("(")[0].strip()
        if not key:
            continue
        m = re.search(re.escape(key), flat)
        if m:
            start = max(0, m.start() - 40)
            end = min(len(flat), m.end() + max_len)
            snippet = clean(flat[start:end])
            if start > 0:
                snippet = "… " + snippet.lstrip("… ")
            if end < len(flat):
                snippet = snippet + " …"
            return snippet
    return flat[:max_len] + ("…" if len(flat) > max_len else "")


# --------------------------------------------------------------------------- GenRank
def fetch_genrank(api_key: str, *, force: bool = False) -> dict:
    auth = {"Authorization": f"Bearer {api_key}"}

    def get(path: str, **params) -> tuple[int, dict, dict]:
        params.setdefault("language", "ko")
        url = f"{GENRANK_BASE}{path}?{urllib.parse.urlencode(params)}"
        status, body, rh = http_get_json(url, auth, use_etag=not force)
        quota = rh.get("x-quota-remaining")
        if quota is not None:
            log_entry({"source": "genrank", "path": path, "status": status,
                       "quota_remaining": quota,
                       "month_remaining": rh.get("x-quota-month-remaining")})
        return status, body, rh

    # 1) 완료된 최신 측정 주 확인
    _, runs_body, _ = get("/runs", weeks=3)
    runs = runs_body.get("runs", [])
    completed = [r for r in runs if r.get("status") == "completed" and r.get("scope") == "national"]
    latest = max(completed, key=lambda r: r["week_start"]) if completed else None
    week_start = latest["week_start"] if latest else None
    if not week_start:
        raise RuntimeError("완료된 national run을 찾지 못했습니다")

    # 2) 카테고리별 질문 목록
    q_lists: dict[str, list[dict]] = {}
    for key in ("events-entertainment", "events-cultural"):
        _, body, _ = get(f"/categories/{key}/questions", limit=200)
        q_lists[key] = body.get("questions", [])
    all_questions = {q["slug"]: {**q, "_category": cat} for cat, qs in q_lists.items() for q in qs}

    states: dict[str, dict] = {}
    for qs in q_lists.values():
        for q in qs:
            states.setdefault(q["slug"], []).append(q.get("status"))

    tracked = []
    for slug, cat, genre_hint in TRACKED:
        q = all_questions.get(slug)
        if not q:
            continue
        if q.get("status") != "active":
            continue
        tracked.append((slug, cat, genre_hint, q))

    # 3) 질문 결과(원문 답변·엔티티·인용) — 질문 수만큼 쿼터 차감
    results_by_slug: dict[str, dict] = {}
    for i in range(0, len(tracked), 40):
        chunk = tracked[i:i + 40]
        _, body, _ = get("/questions/results", slugs=",".join(t[0] for t in chunk))
        for res in body.get("results", []):
            results_by_slug[res["question"]["slug"]] = res

    # 4) 질문별 history (top10 + 4주 언급 추이)
    histories: dict[str, dict] = {}
    for slug, *_ in tracked:
        _, body, _ = get(f"/questions/{slug}/history", weeks=4)
        histories[slug] = body

    # 5) 카테고리 순위·매트릭스
    categories = []
    for key in ("events-entertainment", "events-cultural"):
        _, rank_body, _ = get(f"/categories/{key}/rankings", limit=10)
        _, matrix_body, _ = get(f"/categories/{key}/matrix", limit=15)
        q_meta = next((c for c in [rank_body.get("category")] if c), {}) or {}
        categories.append({
            "key": key,
            "name_ko": q_meta.get("name_ko") or ("엔터테인먼트 이벤트" if key == "events-entertainment" else "문화 이벤트"),
            "genrank_url": f"https://www.genrank.com/ko-kr/c/{key}",
            "week_start": rank_body.get("week_start"),
            "methodology_version": rank_body.get("methodology_version"),
            "questions_count": sum(1 for q in q_lists.get(key, []) if q.get("status") == "active"),
            "brands_count": None,
            "question_slugs": [s for s, c, *_ in tracked if c == key],
            "rankings": [
                {
                    "rank": r["rank"], "id": r.get("id"), "slug": r["slug"], "name": r["name"],
                    "score": r["score"], "previous_rank": r.get("previous_rank"),
                    "genrank_url": f"https://www.genrank.com/ko-kr/e/{r['slug']}",
                }
                for r in rank_body.get("rankings", [])
            ],
            "matrix": {
                "from_week": matrix_body.get("window", {}).get("from_week"),
                "to_week": matrix_body.get("window", {}).get("to_week"),
                "surfaces": matrix_body.get("surfaces", []),
                "rows": matrix_body.get("rows", []),
            },
        })

    # 6) 정규화
    models_global: dict[str, dict] = {}
    questions_out: list[dict] = []

    for slug, cat, genre_hint, qmeta in tracked:
        res = results_by_slug.get(slug)
        if not res:
            continue
        hist = histories.get(slug, {})
        res_models = res.get("models", [])
        model_meta = {m["model_id"]: m for m in res_models}
        responses = res.get("responses", [])

        # 모델 순서: 가중치 내림차순
        ordered_model_ids = [m["model_id"] for m in sorted(res_models, key=lambda m: -m.get("weight", 0))]

        q_models = []
        for mid in ordered_model_ids:
            meta = model_meta.get(mid, {"model_id": mid, "name": mid, "weight": 0})
            resp = next((r for r in responses if r["model_id"] == mid), None)
            label, provider = MODEL_LABELS.get(mid, (meta.get("name", mid), meta.get("provider", "")))
            models_global.setdefault(mid, {
                "model_id": mid, "name": label, "model_name": meta.get("name", label),
                "provider": provider, "weight": meta.get("weight", 0),
            })
            if resp:
                ents = sorted(resp.get("entities", []), key=lambda e: (e.get("rank") is None, e.get("rank") or 0))
                q_models.append({
                    "model_id": mid,
                    "name": label,
                    "model_name": meta.get("name", ""),
                    "weight": meta.get("weight", 0),
                    "status": resp.get("status", "ok"),
                    "measured_at": resp.get("measured_at"),
                    "names": [e["name"] for e in ents],
                    "entity_ids": [e["id"] for e in ents],
                    "first_entity_id": ents[0]["id"] if ents else None,
                    "response_text": resp.get("response_text", ""),
                    "citations": [
                        {"url": c.get("url"), "domain": c.get("domain"), "title": c.get("title")}
                        for c in (resp.get("citations") or [])[:8]
                    ],
                })
            else:
                q_models.append({"model_id": mid, "name": label, "model_name": meta.get("name", ""),
                                 "weight": meta.get("weight", 0), "status": "empty", "names": [],
                                 "entity_ids": [], "first_entity_id": None, "response_text": "", "citations": []})

        responses_by_model = {m["model_id"]: m for m in q_models}
        ok_model_ids = [m["model_id"] for m in q_models if m.get("status", "ok") == "ok"]

        # cells_4w: 엔티티별 멘션·시도 합계
        cells = res.get("cells_4w", {}).get("cells", [])
        cells_from = res.get("cells_4w", {}).get("from_week")
        cells_to = res.get("cells_4w", {}).get("to_week")
        cell_by_entity: dict[str, dict] = {}
        for c in cells:
            eid = c.get("entity_id")
            if not eid:
                continue
            acc = cell_by_entity.setdefault(eid, {"mentions": 0, "trials": 0, "rank_sum": 0.0, "rank_n": 0})
            acc["mentions"] += c.get("mentions", 0) or 0
            acc["trials"] += c.get("trials", 0) or 0
            if c.get("mean_rank") is not None and (c.get("mentions") or 0) > 0:
                acc["rank_sum"] += c["mean_rank"]
                acc["rank_n"] += 1

        # history: 주별 · 모델별 mentioned/rank
        hist_weeks = sorted({p["week_start"] for p in hist.get("points", []) if p.get("week_start")})
        points_by_entity_week: dict[str, dict[str, dict]] = {}
        for p in hist.get("points", []):
            points_by_entity_week.setdefault(p["entity_id"], {}).setdefault(p["week_start"], {})[p.get("model_id")] = p

        # history entities 순서 = 현재 질문 순위(공식)
        hist_entities = hist.get("entities", [])
        result_entities = {e["id"]: e for e in res.get("entities", [])}
        top = []
        for idx, he in enumerate(hist_entities[:10], start=1):
            eid = he["id"]
            acc = cell_by_entity.get(eid, {"mentions": 0, "trials": 0})
            mentioned_ids = [mid for mid in ok_model_ids
                             if eid in (responses_by_model.get(mid, {}).get("entity_ids") or [])]
            trend = []
            for w in hist_weeks:
                wk = points_by_entity_week.get(eid, {}).get(w, {})
                trend.append(sum(1 for mid in ok_model_ids if wk.get(mid, {}).get("mentioned")))
            # 원문 한 줄: 이 작품을 가장 앞 순위로 부른 모델의 응답에서 추출
            best_model = None
            best_rank = 999
            for mid in mentioned_ids:
                r = next((x for x in responses if x["model_id"] == mid), {})
                for en in r.get("entities", []):
                    if en.get("id") == eid and (en.get("rank") or 999) < best_rank:
                        best_rank = en.get("rank") or 999
                        best_model = mid
            excerpt = ""
            if best_model:
                m = responses_by_model.get(best_model, {})
                excerpt = extract_excerpt(m.get("response_text", ""), [he["name"]])
            top.append({
                "rank": idx,
                "id": eid,
                "slug": he["slug"],
                "name": he["name"],
                "mentions": acc["mentions"],
                "of": acc["trials"] or (len(ok_model_ids) * 4),
                "score": None,
                "previous_rank": None,
                "trend": trend,
                "trend_weeks": hist_weeks,
                "mentioned_by_ids": mentioned_ids,
                "genrank_url": f"https://www.genrank.com/ko-kr/e/{he['slug']}",
                "excerpt": excerpt,
                "excerpt_model": (MODEL_LABELS.get(best_model, (responses_by_model.get(best_model, {}).get("name", "")))[0] if best_model else ""),
            })

        questions_out.append({
            "slug": slug,
            "text": res.get("question", {}).get("text") or qmeta.get("text"),
            "category_key": cat,
            "genre_hint": genre_hint,
            "intent": res.get("question", {}).get("intent") or qmeta.get("intent"),
            "topic": res.get("question", {}).get("topic") or qmeta.get("topic"),
            "status": res.get("question", {}).get("status", "active"),
            "genrank_url": f"https://www.genrank.com/ko-kr/q/{slug}",
            "answers_max": len(res_models) * 4,
            "week_start": res.get("week_start", week_start),
            "methodology_version": res.get("methodology_version"),
            "weeks_measured": qmeta.get("weeks_measured"),
            "first_measured_week": qmeta.get("first_measured_week"),
            "cells_4w": {"from_week": cells_from, "to_week": cells_to},
            "models": q_models,
            "top": top,
        })

    snapshot = {
        "mode": "live",
        "source": "api",
        "api_version": "v2",
        "provenance": "GenRank.com API v2 (questions/results, questions/history, categories/rankings, categories/matrix, runs) 응답을 정규화한 스냅샷입니다.",
        "source_url": "https://www.genrank.com/data/api",
        "week": f"{week_start[:4]}-{_week_of_year(week_start)}",
        "week_start": week_start,
        "measured_at": week_start,
        "methodology_version": next((r.get("methodology_version") for r in runs_body.get("runs", [])
                                     if r.get("week_start") == week_start), None) or "7.3",
        "fetched_at": now_kst(),
        "answers_per_entity_max": 24,
        "runs": [{"week_start": r["week_start"], "status": r["status"], "scope": r["scope"],
                  "questions_total": r.get("questions_total"), "completed_at": r.get("completed_at")}
                 for r in runs[:6]],
        "models": list(models_global.values()),
        "questions": questions_out,
        "categories": categories,
    }

    DATA.mkdir(exist_ok=True)
    (DATA / "genrank" / "live.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA / "genrank" / "live.meta.json").write_text(json.dumps({
        "fetched_at": snapshot["fetched_at"], "week_start": week_start,
        "week": snapshot["week"], "methodology_version": snapshot["methodology_version"],
        "questions": [q["slug"] for q in questions_out], "source": "GenRank.com API v2",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return snapshot


def _week_of_year(week_start: str) -> int:
    """GenRank 주차 표기.

    일요일 시작 주(week_start)의 다음 날(월요일)이 속한 ISO 주차를 쓴다.
    예: week_start 2026-12-27 → 월요일 2026-12-28 = ISO 2026-W53 → `2026-53주`
    (공개 페이지의 "주차 2026-53" 표기와 일치).
    """
    d = date.fromisoformat(week_start) + timedelta(days=1)
    iso = d.isocalendar()
    return iso.week


# --------------------------------------------------------------------------- KOPIS
def _xml_text(node, tag: str) -> str:
    if node is None:
        return ""
    el = node.find(tag)
    return (el.text or "").strip() if el is not None and el.text else ""


def _parse_price(price_text: str) -> int | None:
    """pcseguidance에서 가장 낮은 좌석 가격(원)을 뽑는다. '무료'면 0, 알 수 없으면 None."""
    if not price_text:
        return None
    amounts = [int(x.replace(",", "")) for x in re.findall(r"(\d[\d,]*)\s*원", price_text)]
    amounts = [a for a in amounts if a > 0]
    if amounts:
        return min(amounts)
    if "무료" in price_text:
        return 0
    return None


def _parse_runtime(text: str) -> int:
    if not text:
        return 0
    m = re.search(r"(\d+)\s*시간(?:\s*(\d+)\s*분)?", text)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2) or 0)
    m = re.search(r"(\d+)\s*분", text)
    return int(m.group(1)) if m else 0


def _clean_venue_name(name: str) -> str:
    """KOPIS 공연장 표기 정리: '샤롯데씨어터 (샤롯데씨어터)' → '샤롯데씨어터'."""
    name = (name or "").strip()
    for _ in range(3):
        if not name.endswith(")") or " (" not in name:
            break
        depth = 0
        start = None
        for i in range(len(name) - 1, -1, -1):
            if name[i] == ")":
                depth += 1
            elif name[i] == "(":
                depth -= 1
                if depth == 0:
                    start = i
                    break
        if start is None or start == 0:
            break
        core = name[:start].strip()
        inside = name[start + 1:-1].strip()
        if re.sub(r"\s+", "", core) == re.sub(r"\s+", "", inside):
            name = core
        else:
            break
    return name


def _kopis_state_code(text: str) -> str:
    t = (text or "").strip()
    if t in ("공연예정", "01", "예정"):
        return "01"
    if t in ("공연중", "02", "공연중"):
        return "02"
    if t in ("공연완료", "03", "완료"):
        return "03"
    return "02"


def _norm_date(raw: str) -> str:
    raw = (raw or "").strip()
    if re.match(r"^\d{4}\.\d{2}\.\d{2}$", raw):
        return raw.replace(".", "-")
    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        return raw
    return ""


def _kopis_get(path: str, service_key: str, params: dict | None = None, *, retries: int = 2) -> ET.Element:
    """KOPIS XML GET. URL/키는 로그·캐시 파일명에 남기지 않는다(sha1)."""
    CACHE_KOPIS.mkdir(parents=True, exist_ok=True)
    q = {"service": service_key, **(params or {})}
    url = f"{KOPIS_BASE}{path}?{urllib.parse.urlencode(q)}"
    safe_url = f"{KOPIS_BASE}{path}?service=[secret]&{urllib.parse.urlencode(params or {})}"
    key = hashlib.sha1(safe_url.encode()).hexdigest()
    cache_file = CACHE_KOPIS / f"{key}.xml"
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "this-week-stage/1.0"})
            with urllib.request.urlopen(req, timeout=45) as r:
                raw = r.read()
            root = ET.fromstring(raw)
            # KOPIS 오류는 200 + <RESULT><RESULTCODE>로도 온다
            rc = root.findtext(".//RESULTCODE")
            if rc and rc not in ("00", "0"):
                msg = root.findtext(".//RESULTMSG") or ""
                raise RuntimeError(f"KOPIS error {rc}: {msg[:100]}")
            cache_file.write_bytes(raw)
            return root
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
    if cache_file.exists():
        log_entry({"source": "kopis", "path": path, "error": str(last_err)[:120], "note": "실패 → 캐시 사용"})
        return ET.fromstring(cache_file.read_bytes())
    log_entry({"source": "kopis", "path": path, "error": str(last_err)[:120], "note": "실패"})
    raise RuntimeError(str(last_err))


def _kopis_detail(mt20id: str, service_key: str, want_state: str, want_end: str) -> ET.Element:
    """상세 조회(캐시: .cache/kopis/detail/{mt20id}.xml). prfstate·종료일이 그대로면 재사용."""
    detail_dir = CACHE_KOPIS / "detail"
    detail_dir.mkdir(parents=True, exist_ok=True)
    dfile = detail_dir / f"{mt20id}.xml"
    if dfile.exists():
        try:
            old_root = ET.fromstring(dfile.read_bytes())
            old_db = old_root.find("db")
            if old_db is not None and _xml_text(old_db, "prfstate") == want_state and _xml_text(old_db, "prfpdto") == want_end:
                return old_root
        except Exception:
            pass
    root = _kopis_get(f"/pblprfr/{mt20id}", service_key)
    dfile.write_bytes(ET.tostring(root, encoding="utf-8"))
    return root


def _kopis_venue(mt10id: str, service_key: str) -> ET.Element | None:
    venue_dir = CACHE_KOPIS / "venue"
    venue_dir.mkdir(parents=True, exist_ok=True)
    vfile = venue_dir / f"{mt10id}.xml"
    if vfile.exists() and vfile.stat().st_size > 100:
        try:
            return ET.fromstring(vfile.read_bytes())
        except Exception:
            pass
    try:
        root = _kopis_get(f"/prfplc/{mt10id}", service_key, retries=1)
        vfile.write_bytes(ET.tostring(root, encoding="utf-8"))
        return root
    except Exception:
        return None


def fetch_kopis(service_key: str, today: str | None = None, *, max_details: int = 520) -> dict:
    """KOPIS 공연 목록(기간 중 겹치는 공연) + 상세 + 공연장.

    1) pblprfr 목록을 기간(오늘-7일 ~ 오늘+45일) 전체 페이지로 읽는다.
    2) GenRank 엔티티에 매칭되는 공연과, 오늘 공연 중이거나 사이트 주간(7일) 안에 시작하는 공연은 상세를 받는다.
       (나머지는 목록 정보만으로 일정·개수에 포함하고 상세는 받지 않는다 — 호출 절약)
    3) 상세 공연의 공연장(prfplc)을 받는다.
    4) prffest로 축제 목록을 확인해 매칭되는 축제가 있으면 상세를 붙인다.
    """
    from concurrent.futures import ThreadPoolExecutor

    sys.path.insert(0, str(ROOT / "src"))
    from lib.naming import build_alias_index, match_kind  # noqa: E402

    site = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
    if today is None:
        sys.path.insert(0, str(ROOT / "src"))
        from lib.kst import kst_today_str  # noqa: E402
        today = kst_today_str()
    window = site.get("date_window") or [today]
    win_first, win_last = min(window), max(window)
    d0 = date.fromisoformat(today)
    stdate = (d0 - timedelta(days=7)).strftime("%Y%m%d")
    eddate = (d0 + timedelta(days=45)).strftime("%Y%m%d")

    # GenRank 엔티티(라이브 우선)
    genrank_file = DATA / "genrank" / "live.json"
    if not genrank_file.exists():
        genrank_file = sorted((DATA / "genrank").glob("demo_*.json"))[-1]
    genrank = json.loads(genrank_file.read_text(encoding="utf-8"))
    entities: dict[str, str] = {}
    for q in genrank.get("questions", []):
        for e in q.get("top", []):
            entities.setdefault(e["slug"], e["name"])
    alias_rows = []
    aliases_path = DATA / "aliases.csv"
    if aliases_path.exists():
        with aliases_path.open(encoding="utf-8") as f:
            alias_rows = list(csv.DictReader(f))
    alias_by_entity = build_alias_index(alias_rows)

    # 1) 목록 전체 페이지
    list_items: dict[str, dict] = {}
    page = 1
    while page <= 45:
        root = _kopis_get("/pblprfr", service_key, {"stdate": stdate, "eddate": eddate, "cpage": page, "rows": 100})
        dbs = root.findall("db")
        if page == 1:
            log_entry({"source": "kopis", "path": "/pblprfr", "status": "ok", "note": f"stdate={stdate} eddate={eddate}"})
        if not dbs:
            break
        for db in dbs:
            mt20id = _xml_text(db, "mt20id")
            if not mt20id:
                continue
            list_items[mt20id] = {
                "mt20id": mt20id,
                "name": _xml_text(db, "prfnm"),
                "start": _norm_date(_xml_text(db, "prfpdfrom")),
                "end": _norm_date(_xml_text(db, "prfpdto")),
                "end_raw": _xml_text(db, "prfpdto"),
                "venue_name": _xml_text(db, "fcltynm"),
                "poster": _xml_text(db, "poster"),
                "area": _xml_text(db, "area"),
                "genrenm": _xml_text(db, "genrenm"),
                "openrun": _xml_text(db, "openrun"),
                "prfstate_text": _xml_text(db, "prfstate"),
                "festival": _xml_text(db, "festival"),
                "source": "list",
            }
        page += 1

    # 1-2) 축제 목록(넓은 기간)에서 매칭되는 축제 추가
    try:
        fest_start = d0.strftime("%Y%m%d")
        fest_end = (d0 + timedelta(days=370)).strftime("%Y%m%d")
        for fp in range(1, 6):
            froot = _kopis_get("/prffest", service_key, {"stdate": fest_start, "eddate": fest_end, "cpage": fp, "rows": 100}, retries=1)
            fdbs = froot.findall("db")
            if not fdbs:
                break
            for db in fdbs:
                mt20id = _xml_text(db, "mt20id")
                if not mt20id or mt20id in list_items:
                    continue
                fname = _xml_text(db, "prfnm")
                if any(match_kind(slug, ename, fname, alias_by_entity) for slug, ename in entities.items()):
                    list_items[mt20id] = {
                        "mt20id": mt20id, "name": fname,
                        "start": _norm_date(_xml_text(db, "prfpdfrom")), "end": _norm_date(_xml_text(db, "prfpdto")),
                        "end_raw": _xml_text(db, "prfpdto"),
                        "venue_name": _xml_text(db, "fcltynm"), "poster": _xml_text(db, "poster"),
                        "area": "", "genrenm": _xml_text(db, "genrenm"), "openrun": "N",
                        "prfstate_text": _xml_text(db, "prfstate"), "festival": "Y", "source": "fest",
                    }
    except Exception as e:  # noqa: BLE001
        log_entry({"source": "kopis", "path": "/prffest", "error": str(e)[:120], "note": "축제 목록 건너뜀"})

    # 2) 매칭 + 상세 대상 고르기
    matched_ids: set[str] = set()
    for mt20id, it in list_items.items():
        for slug, ename in entities.items():
            if match_kind(slug, ename, it["name"], alias_by_entity):
                matched_ids.add(mt20id)
                break

    priority_ids: list[str] = []
    other_ids: list[str] = []
    for mt20id, it in list_items.items():
        state = _kopis_state_code(it["prfstate_text"]) if it["prfstate_text"] else (
            "01" if today < it["start"] else ("03" if today > it["end"] else "02"))
        it["_state"] = state
        if mt20id in matched_ids:
            priority_ids.append(mt20id)
            continue
        if state == "03" or not it["start"] or not it["end"]:
            continue
        if it["start"] <= today <= it["end"]:
            other_ids.append(mt20id)  # 오늘 공연 중
        elif it["start"] <= win_last and it["end"] >= win_first:
            other_ids.append(mt20id)  # 사이트 주간(7일) 안에 시작/진행
    priority_set = set(priority_ids)
    detail_ids = priority_ids + [x for x in other_ids if x not in priority_set][:max(0, max_details - len(priority_ids))]
    detail_set = set(detail_ids)

    # 3) 상세 병렬 조회
    def load_one(mt20id: str):
        it = list_items[mt20id]
        try:
            root = _kopis_detail(mt20id, service_key, it["prfstate_text"], it.get("end_raw", ""))
        except Exception:
            try:
                root = ET.fromstring((CACHE_KOPIS / "detail" / f"{mt20id}.xml").read_bytes())
            except Exception:
                return mt20id, None
        return mt20id, root

    details: dict[str, ET.Element] = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        # 종료일 원문(점 표기)이 필요하므로 목록의 prfpdto 원문을 다시 대조
        details = {k: v for k, v in ex.map(load_one, detail_ids) if v is not None}

    # 4) 공연장
    detail_dbs = {mid: root.find("db") for mid, root in details.items() if root.find("db") is not None}
    venue_ids = {(_xml_text(db, "mt10id")) for db in detail_dbs.values() if _xml_text(db, "mt10id")}
    venue_roots: dict[str, ET.Element | None] = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        for vid, vr in zip(sorted(venue_ids), ex.map(lambda v: _kopis_venue(v, service_key), sorted(venue_ids))):
            venue_roots[vid] = vr
    venues_out: dict[str, dict] = {}
    for vid, root in venue_roots.items():
        if root is None:
            continue
        vdb = root.find("db")
        if vdb is None:
            continue
        area = _xml_text(vdb, "area") or ""
        venues_out[vid] = {
            "id": vid,
            "name": _clean_venue_name(_xml_text(vdb, "fcltynm")),
            "region": AREA_MAP.get(area) or "etc",
            "district": "",
            "address": _xml_text(vdb, "adres"),
            "seats": _xml_text(vdb, "seatscale"),
            "suyu": _xml_text(vdb, "suyu"),
            "parking": _xml_text(vdb, "parkinglot"),
            "phone": _xml_text(vdb, "telno"),
            "homepage": _xml_text(vdb, "relateurl"),
            "demo": False,
        }
    venue_by_norm: dict[str, str] = {}
    for vid, v in venues_out.items():
        venue_by_norm.setdefault(re.sub(r"\s+", "", v["name"]), vid)

    # 5) 성능 레코드 만들기
    performances: list[dict] = []

    def base_record(it: dict) -> dict:
        start, end = it["start"], it["end"]
        state = "01" if today < start else ("03" if today > end else "02")
        genre = KOPIS_GENRE_NAME.get(it["genrenm"], "etc")
        region = AREA_MAP.get(it["area"]) or AREA_MAP.get((it["area"] or "")[:4]) or "etc"
        return {
            "id": it["mt20id"], "name": it["name"], "genre": genre,
            "prfstate": state, "kopis_prfstate": _kopis_state_code(it["prfstate_text"]) if it["prfstate_text"] else state,
            "start": start, "end": end,
            "venue_id": "", "venue_name": it["venue_name"], "region": region, "district": "",
            "age": "", "runtime_min": 0, "price_from": None, "price_text": "", "times": "",
            "cast": "", "crew": "", "story": "", "kids": False, "relates": [], "note": "",
            "poster": it.get("poster", ""), "detail_loaded": False, "demo": False,
        }

    for mt20id, it in list_items.items():
        # 목록만 있는 항목: 사이트 주간과 겹치거나 매칭된 것만 남긴다
        if mt20id not in detail_set:
            if mt20id not in matched_ids:
                if not (it["start"] and it["end"] and it["start"] <= win_last and it["end"] >= win_first):
                    continue
            if it["_state"] == "03" and mt20id not in matched_ids:
                continue
        rec = base_record(it)
        db = detail_dbs.get(mt20id)
        if db is not None:
            dstart = _norm_date(_xml_text(db, "prfpdfrom")) or rec["start"]
            dend = _norm_date(_xml_text(db, "prfpdto")) or rec["end"]
            darea = _xml_text(db, "area")
            dgen = _xml_text(db, "genrenm") or it["genrenm"]
            mt10id = _xml_text(db, "mt10id")
            venue_name = _clean_venue_name(_xml_text(db, "fcltynm") or it["venue_name"])
            # fcltynm에 "이름 (지점)" 또는 "이름 [지역]"이 붙는 경우 정리하지 않고 원문 유지
            v = venues_out.get(mt10id)
            venue_key = mt10id or f"v-{hashlib.sha1(venue_name.encode()).hexdigest()[:8]}"
            if v is None:
                vnorm = re.sub(r"\s+", "", venue_name)
                venue_key = venue_by_norm.get(vnorm, venue_key)
                if venue_key not in venues_out:
                    venues_out[venue_key] = {
                        "id": venue_key, "name": venue_name, "region": AREA_MAP.get(darea) or rec["region"],
                        "district": "", "address": "", "seats": "", "suyu": "", "parking": "", "phone": "", "demo": False,
                    }
            relates = [{"name": _xml_text(rel, "relatenm") or "예매처", "url": _xml_text(rel, "relateurl")}
                       for rel in db.findall("relates/relate")]
            relates = [r for r in relates if r["url"]]
            relates.append({
                "name": "KOPIS 공연 정보",
                "url": f"https://www.kopis.or.kr/por/db/pblprfr/pblprfr.do?menuId=MNU_00020&searchKeyword={urllib.parse.quote(rec['name'])}",
            })
            price_text = _xml_text(db, "pcseguidance")
            rec.update({
                "start": dstart, "end": dend,
                "prfstate": "01" if today < dstart else ("03" if today > dend else "02"),
                "kopis_prfstate": _kopis_state_code(_xml_text(db, "prfstate")),
                "genre": KOPIS_GENRE_NAME.get(dgen, rec["genre"]),
                "region": AREA_MAP.get(darea) or rec["region"],
                "venue_id": venue_key, "venue_name": venue_name,
                "age": _xml_text(db, "prfage"),
                "runtime_min": _parse_runtime(_xml_text(db, "prfruntime")),
                "price_from": _parse_price(price_text), "price_text": price_text,
                "times": _xml_text(db, "dtguidance"),
                "cast": _xml_text(db, "prfcast"),
                "crew": _xml_text(db, "prfcrew"),
                "story": _xml_text(db, "sty"),
                "kids": (_xml_text(db, "child") == "Y") or ("아동" in dgen) or ("가족" in dgen),
                "relates": relates,
                "detail_loaded": True,
            })
        else:
            # 목록만 있는 항목 → 공연장 이름 기준의 합성 공연장
            vnorm = re.sub(r"\s+", "", it["venue_name"])
            if vnorm in venue_by_norm:
                rec["venue_id"] = venue_by_norm[vnorm]
                rec["region"] = venues_out[rec["venue_id"]]["region"] or rec["region"]
            else:
                vid = f"v-{hashlib.sha1(it['venue_name'].encode()).hexdigest()[:8]}"
                if vid not in venues_out:
                    venues_out[vid] = {
                        "id": vid, "name": it["venue_name"], "region": rec["region"], "district": "",
                        "address": "", "seats": "", "suyu": "", "parking": "", "phone": "", "demo": False,
                        "partial": True,
                    }
                    venue_by_norm[vnorm] = vid
                rec["venue_id"] = vid
            rec["relates"] = [{
                "name": "KOPIS 공연 정보",
                "url": f"https://www.kopis.or.kr/por/db/pblprfr/pblprfr.do?menuId=MNU_00020&searchKeyword={urllib.parse.quote(rec['name'])}",
            }]
        performances.append(rec)

    performances.sort(key=lambda p: (p["start"], p["name"]))
    snapshot = {
        "mode": "live",
        "source": "api",
        "provenance": "KOPIS 공연예술통합전산망 OpenAPI(pblprfr 목록·상세, prfplc 공연장, prffest 축제) 응답을 정규화한 스냅샷입니다.",
        "source_url": "https://www.kopis.or.kr",
        "snapshot_at": now_kst(),
        "today": today,
        "stats": {
            "list_total": len(list_items),
            "details": len(detail_dbs),
            "list_only": sum(1 for p in performances if not p.get("detail_loaded")),
            "venues": len(venues_out),
            "matched_ids": len(matched_ids),
            "window": [win_first, win_last],
        },
        "performances": performances,
        "venues": list(venues_out.values()),
    }
    (DATA / "kopis" / "live.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    return snapshot


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--genrank", action="store_true")
    ap.add_argument("--kopis", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--force", action="store_true", help="ETag 캐시를 건너뛰고 모두 새로 요청")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    do_all = args.all or not (args.genrank or args.kopis)
    rc = 0
    if (do_all or args.genrank):
        key = os.environ.get("GENRANK_API_KEY", "").strip()
        if not key:
            print("[genrank] GENRANK_API_KEY 없음 → 건너뜀 (데모 스냅샷 유지)")
        else:
            try:
                snap = fetch_genrank(key, force=args.force)
                print(f"[genrank] OK week={snap['week']} ({snap['week_start']}) questions={len(snap['questions'])} "
                      f"top={sum(len(q['top']) for q in snap['questions'])} models={len(snap['models'])}")
            except Exception as e:  # noqa: BLE001
                rc = 1
                log_entry({"source": "genrank", "error": str(e)[:200]})
                print(f"[genrank] 실패: {e}")
    if (do_all or args.kopis):
        key = os.environ.get("KOPIS_SERVICE_KEY", "").strip()
        if not key:
            print("[kopis] KOPIS_SERVICE_KEY 없음 → 건너뜀 (데모 일정 유지, 화면에 'KOPIS 연동 대기' 표시)")
        else:
            try:
                snap = fetch_kopis(key)
                print(f"[kopis] OK perfs={len(snap['performances'])} venues={len(snap['venues'])} today={snap['today']}")
                err = DATA / "kopis" / "error.json"
                if err.exists():
                    err.unlink()
            except Exception as e:  # noqa: BLE001
                rc = 1
                log_entry({"source": "kopis", "error": str(e)[:200]})
                (DATA / "kopis" / "error.json").write_text(json.dumps({
                    "at": now_kst(), "error": str(e)[:300],
                    "note": "KOPIS 응답을 받지 못해 이전/데모 일정을 표시합니다.",
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[kopis] 실패: {e}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
