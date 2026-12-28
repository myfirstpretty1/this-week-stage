"""화면에 보여 주는 발견 수치 계산(코드 공개).

모든 수치는 `Snapshot`(GenRank 스냅샷 + KOPIS 스냅샷)에서 매번 다시 계산합니다.
숫자를 코드에 적어 두지 않습니다.

용어
- 이번 주 AI 추천: 이번 주(측정 주) GenRank.com 질문 top10 엔티티 중 이번 주 AI 답변
  (`mentioned_by_ids`)에서 한 곳 이상 이름을 올린 것(ai_mentioned > 0).
- 최근 4주 누적 순위 전용(0/6): 질문 top10에는 있으나 이번 주 AI 답변에서는 0곳인 것.
  이번 주 AI 추천 목록·관람 가능 집계에는 절대 넣지 않습니다.
- KOPIS 일정 미확인: GenRank 이름과 이어지는 공연을 이번 수집 범위에서 찾지 못한 것.
"""
from __future__ import annotations

from .data import STATE_KEYS, Snapshot, fmt_date_ko, parse_date, WEEKDAY_KO
from .kst import is_kr_holiday
from .links import kopis_search_url, naver_search_url


def _ai_perfs(s: Snapshot, day: str, region: str = "all", genre: str = "all") -> list[dict]:
    return [p for p in s.filter_perfs(day, region, genre) if p["is_ai"]]


def _empty_states() -> dict:
    return {k: 0 for k in STATE_KEYS}


def _unmatched_rows(s: Snapshot, question_slug: str | None = None) -> list[dict]:
    """KOPIS 일정 미확인 엔티티(링크·사유 태그 포함)."""
    rows = []
    for ent in s.entities.values():
        if ent["perf_ids"]:
            continue
        l = ent["primary"]
        if question_slug and l["question_slug"] != question_slug:
            continue
        is_festival = l["question_slug"] in ("cultural-best-general-5", "cultural-best-general", "entertainment-best-general-4") or any(
            w in ent["name"] for w in ("축제", "페스티벌", "빛초롱", "정원전", "광화문", "군항제", "라이트", "민트 라이프", "랩비트", "RAPBEAT")
        )
        rows.append({
            "slug": ent["slug"],
            "name": ent["name"],
            "genrank_url": ent["genrank_url"],
            "question_slug": l["question_slug"],
            "question_text": l["question_text"],
            "question_url": l["question_url"],
            "rank": l["rank"],
            "mentions": l["mentions"],
            "of": l["of"],
            "ai_mentioned": l["ai_mentioned"],
            "ai_answered": l["ai_answered"],
            "is_this_week": ent["is_this_week"],
            "kind": "페스티벌·지역행사" if is_festival else "공연명 불일치·수집 범위 밖",
            "kopis_search": kopis_search_url(ent["name"]),
            "naver_search": naver_search_url(ent["name"]),
        })
    rows.sort(key=lambda r: (0 if r["is_this_week"] else 1, -r["mentions"], r["rank"], r["name"]))
    return rows


def _model_recommendations(s: Snapshot) -> dict[str, dict]:
    """AI 모델별 이번 주 추천(질문 6개 top10에 오른 엔티티, 질문 간 중복 제거)."""
    recs: dict[str, dict] = {m["model_id"]: {} for m in s.models}
    for q in s.questions:
        for e in q["top"]:
            for mid in (e.get("mentioned_by_ids") or []):
                if mid in recs:
                    recs[mid].setdefault(e["slug"], []).append(q["slug"])
    return recs


def compute_scorecard(s: Snapshot, day: str) -> dict:
    """「AI 헛추천 성적표」 — 날짜 하루 기준 AI별 관람 가능/휴연/일정 미확인.

    총점(정확도) = 관람 가능 ÷ (관람 가능 + 휴연 + 공연 예정 + 종료) × 100.
    KOPIS 일정 미확인은 관람 불가로 계산하지 않고 분모에서 제외한다(별도 표기).
    """
    recs = _model_recommendations(s)
    by_model: list[dict] = []
    for idx, m in enumerate(s.models):
        items = recs.get(m["model_id"], {})
        st = _empty_states()
        for slug in items:
            st[s.entity_state_on(s.entities[slug], day)] += 1
        ok = st["공연중"]
        off = st["휴연"]
        upcoming = st["예정"]
        ended = st["종료"]
        unknown = st["미등록"] + st["시간표 미확인"]
        verified = ok + off + upcoming + ended
        recommended = len(items)
        n = recommended or 1
        by_model.append({
            "model_id": m["model_id"],
            "name": m["name"],
            "model_name": m.get("model_name", ""),
            "provider": m.get("provider", ""),
            "weight": m.get("weight", 0),
            "recommended": recommended,
            "ok": ok,
            "off": off,
            "upcoming": upcoming,
            "ended": ended,
            "unknown": unknown,
            "verified": verified,
            "score": round(ok * 100 / verified, 1) if verified else None,
            "pct_ok": round(ok * 100 / n, 1),
            "pct_off": round(off * 100 / n, 1),
            "pct_upcoming": round(upcoming * 100 / n, 1),
            "pct_ended": round(ended * 100 / n, 1),
            "pct_unknown": round(unknown * 100 / n, 1),
            "entities": sorted(items.keys()),
            "_idx": idx,
        })
    # 순위: 총점 내림차순 → 관람 가능 편수 → 검증 편수 → 모델 순서
    ranked = sorted(
        by_model,
        key=lambda r: (-(r["score"] if r["score"] is not None else -1.0), -r["ok"], -r["verified"], r["_idx"]),
    )
    rank = 0
    prev = object()
    for i, r in enumerate(ranked, 1):
        if r["score"] != prev:
            rank = i
            prev = r["score"]
        r["rank"] = rank
    totals = {k: sum(r[k] for r in by_model) for k in ("recommended", "ok", "off", "upcoming", "ended", "unknown", "verified")}
    totals["score"] = round(totals["ok"] * 100 / totals["verified"], 1) if totals["verified"] else None
    totals["models"] = len(by_model)
    totals["union"] = sum(1 for e in s.entities.values() if e.get("is_this_week"))

    # 질문별 × AI별 (관람 가능 / 검증)
    question_matrix = []
    for q in s.questions:
        cells = []
        for m in s.models:
            st = _empty_states()
            rec = 0
            for e in q["top"]:
                if m["model_id"] in (e.get("mentioned_by_ids") or []):
                    rec += 1
                    st[s.entity_state_on(s.entities[e["slug"]], day)] += 1
            ok = st["공연중"]
            verified = ok + st["휴연"] + st["예정"] + st["종료"]
            cells.append({
                "model_id": m["model_id"], "name": m["name"], "rec": rec, "ok": ok, "verified": verified,
                "score": round(ok * 100 / verified, 1) if verified else None,
            })
        question_matrix.append({"slug": q["slug"], "text": q["text"], "url": q["url"], "cells": cells})

    # 그 날 ‘헛추천(휴연)’·‘공연 예정/종료’에 걸린 AI별 추천 이름 (표 아래 근거)
    off_examples = []
    for r in ranked:
        items = recs.get(r["model_id"], {})
        names = []
        for slug in sorted(items):
            st = s.entity_state_on(s.entities[slug], day)
            if st in ("휴연", "예정", "종료"):
                names.append({"name": s.entities[slug]["name"], "state": st, "label": s.entity_state_label(st)})
        if names:
            off_examples.append({"model": r["name"], "names": names})

    return {
        "day": day,
        "date_label": fmt_date_ko(day, True),
        "month_day": f"{parse_date(day).month}.{parse_date(day).day}",
        "weekday": WEEKDAY_KO[parse_date(day).weekday()],
        "is_holiday": is_kr_holiday(day),
        "rows": ranked,
        "by_model": by_model,
        "totals": totals,
        "question_matrix": question_matrix,
        "off_examples": off_examples,
    }


def compute_findings(s: Snapshot) -> dict:
    today = s.today
    qsum = s.ai_question_counts(today)
    all_states = _empty_states()
    for st in qsum.values():
        for k, v in st.items():
            all_states[k] = all_states.get(k, 0) + v

    entities = list(s.entities.values())
    week_ents = [e for e in entities if e["is_this_week"]]
    cum_ents = [e for e in entities if not e["is_this_week"]]
    matched_entities = [e for e in entities if e["perf_ids"]]
    matched_week = [e for e in matched_entities if e["is_this_week"]]
    unmatched = [e for e in entities if not e["perf_ids"]]
    unmatched_week = [e for e in unmatched if e["is_this_week"]]

    # 이번 주 AI 추천 엔티티의 오늘 상태(중복 질문 제거, 46편)
    week_state = _empty_states()
    for e in week_ents:
        st = s.entity_state_on(e, today)
        week_state[st] = week_state.get(st, 0) + 1

    ai_today_all = _ai_perfs(s, today, "all", "all")
    ai_today_seoul = _ai_perfs(s, today, "seoul", "all")
    cum_today_all = s.cumulative_perfs(today, "all", "all")
    cum_today_seoul = s.cumulative_perfs(today, "seoul", "all")
    missed_today_all = s.missed_perfs(today, "all", "all")
    missed_today_seoul = s.missed_perfs(today, "seoul", "all")
    unknown_today_all = s.unknown_time_perfs(today, "all", "all")
    unknown_today_seoul = s.unknown_time_perfs(today, "seoul", "all")

    # 이번 주말(토·일)에 실제로 볼 수 있는 이번 주 AI 추천 공연(중복 제거)
    weekend_dates = [d for d in s.date_window if parse_date(d).weekday() >= 5]
    weekend_ids: set[str] = set()
    weekend_seoul_ids: set[str] = set()
    for d in weekend_dates:
        for p in _ai_perfs(s, d, "all", "all"):
            weekend_ids.add(p["id"])
        for p in _ai_perfs(s, d, "seoul", "all"):
            weekend_seoul_ids.add(p["id"])

    # 질문별 요약
    question_rows = []
    for q in s.questions:
        st = qsum[q["slug"]]
        q_ai_today = [p for p in ai_today_all if any(
            e["slug"] in {x["slug"] for x in q["top"]} for e in p["week_entities"]
        )]
        question_rows.append({
            "slug": q["slug"],
            "text": q["text"],
            "genre_hint": q.get("genre_hint", ""),
            "url": q["url"],
            "genrank_url": q["genrank_url"],
            "states": st,
            "onstage": st.get("공연중", 0),
            "onstage_perfs": len(q_ai_today),
            "models_ok": q["models_ok"],
            "first_choice_distinct": q["first_choice_distinct"],
            "first_choices": [
                {"name": fc["name"], "models": [m["name"] for m in fc["models"]]}
                for fc in sorted(q["first_choices"], key=lambda x: -len(x["models"]))
            ],
        })

    # AI별 1위가 갈리는지 (전체 질문)
    diversity_rows = []
    for q in s.questions:
        ok = q["models_ok"]
        diversity_rows.append({
            "question": q["text"],
            "question_url": q["url"],
            "distinct": q["first_choice_distinct"],
            "of": ok,
            "firsts": [
                {"model": m["name"], "first": (m.get("names") or ["(답변 없음)"])[0], "weight": m.get("weight", 0)}
                for m in q["models"]
            ],
        })

    # 가격 통계 (오늘 실제 회차가 확인된 이번 주 AI 추천 공연, KOPIS 기준)
    priced = [p for p in ai_today_all if (p.get("price_from") or 0) > 0]
    price_avg = round(sum(p["price_from"] for p in priced) / len(priced)) if priced else 0
    price_min = min((p["price_from"] for p in priced), default=0)
    price_max = max((p["price_from"] for p in priced), default=0)
    price_max_perf = max(priced, key=lambda p: p["price_from"], default=None)
    price_free = sum(1 for p in ai_today_all if p.get("price_from") == 0)
    price_unknown = sum(1 for p in ai_today_all if p.get("price_from") is None)

    div_sorted = sorted(
        question_rows,
        key=lambda r: (r["first_choice_distinct"] / max(r["models_ok"], 1), r["first_choice_distinct"]),
        reverse=True,
    )
    top_diversity = div_sorted[0] if div_sorted else None
    low_diversity = div_sorted[-1] if div_sorted else None

    # 겨울 축제 질문 1위 엔티티의 오늘 상태
    winter_q = s.question_map.get("cultural-best-general-5")
    winter = None
    if winter_q and winter_q["top"]:
        we = winter_q["top"][0]
        wstate = s.entity_state_on(s.entities[we["slug"]], today)
        winter = {
            "entity": we,
            "question_slug": winter_q["slug"],
            "question_text": winter_q["text"],
            "state": wstate,
            "state_label": s.entity_state_label(wstate),
        }

    q1 = s.question_map.get("entertainment-best-general-5")
    holiday_dates = [d for d in s.date_window if is_kr_holiday(d)]

    return {
        "today": today,
        "today_clamped": s.today_clamped,
        "holiday_dates": holiday_dates,
        "week": s.week,
        "measured_at": s.measured_at,
        "methodology": s.methodology,
        "question_count": len(s.questions),
        "model_count": len(s.models),
        "unique_entities": len(entities),
        "week_entities": len(week_ents),
        "cumulative_only_entities": len(cum_ents),
        "matched_entities": len(matched_entities),
        "matched_week_entities": len(matched_week),
        "unmatched_entities": len(unmatched),
        "unmatched_week_entities": len(unmatched_week),
        "state_totals": all_states,
        "week_state_totals": week_state,
        "week_state_total_count": sum(week_state.values()),
        "ai_onstage_today_all": len(ai_today_all),
        "ai_onstage_today_seoul": len(ai_today_seoul),
        "cum_only_today_all": len(cum_today_all),
        "cum_only_today_seoul": len(cum_today_seoul),
        "missed_today_all": len(missed_today_all),
        "missed_today_seoul": len(missed_today_seoul),
        "unknown_time_today_all": len(unknown_today_all),
        "unknown_time_today_seoul": len(unknown_today_seoul),
        "weekend_dates": weekend_dates,
        "weekend_ai_all": len(weekend_ids),
        "weekend_ai_seoul": len(weekend_seoul_ids),
        "question_rows": question_rows,
        "diversity_rows": diversity_rows,
        "price_avg": price_avg,
        "price_min": price_min,
        "price_max": price_max,
        "price_count": len(priced),
        "price_free": price_free,
        "price_unknown": price_unknown,
        "price_max_name": price_max_perf["name"] if price_max_perf else "",
        "top_diversity": top_diversity,
        "low_diversity": low_diversity,
        "winter": winter,
        "kopis_total": len(s.perfs),
        "q1_slug": q1["slug"] if q1 else None,
        "unmatched_rows": _unmatched_rows(s),
        "scorecard": compute_scorecard(s, today),
        "scorecard_week_total_hint": [d for d in s.date_window],
    }


def question_findings(s: Snapshot, q: dict) -> dict:
    today = s.today
    states = _empty_states()
    rows = []
    for e in q["top"]:
        ent = s.entities[e["slug"]]
        st = s.entity_state_on(ent, today)
        states[st] = states.get(st, 0) + 1
        perfs_today = s.entity_perfs_on(ent, today)
        rows.append({
            **e,
            "state": st,
            "state_label": s.entity_state_label(st),
            "is_this_week": ent["is_this_week"],
            "perfs_today": perfs_today,
            "perf_ids": ent["perf_ids"],
            "kopis_search": kopis_search_url(e["name"]),
            "naver_search": naver_search_url(e["name"]),
        })
    weekend_ids: set[str] = set()
    for d in s.date_window:
        if parse_date(d).weekday() >= 5:
            for e in q["top"]:
                ent = s.entities[e["slug"]]
                for p in s.entity_perfs_on(ent, d):
                    weekend_ids.add(p["id"])
    week_rows = [r for r in rows if r["is_this_week"]]
    return {
        "states": states,
        "rows": rows,
        "week_rows": len(week_rows),
        "week_onstage_today": sum(1 for r in week_rows if r["state"] == "공연중"),
        "weekend_count": len(weekend_ids),
        "onstage_today": states["공연중"],
        "models_ok": q["models_ok"],
        "first_choices": [
            {"name": fc["name"], "models": [m["name"] for m in fc["models"]]}
            for fc in sorted(q["first_choices"], key=lambda x: -len(x["models"]))
        ],
    }
