"""화면에 보여 주는 발견 수치 계산(코드 공개).

모든 수치는 `Snapshot`(GenRank 스냅샷 + KOPIS 스냅샷)에서 매번 다시 계산합니다.
숫자를 코드에 적어 두지 않습니다.
"""
from __future__ import annotations

from .data import Snapshot, parse_date


def _ai_perfs(s: Snapshot, day: str, region: str = "all", genre: str = "all") -> list[dict]:
    return [p for p in s.filter_perfs(day, region, genre) if p["is_ai"]]


def compute_findings(s: Snapshot) -> dict:
    today = s.today
    qsum = s.ai_question_counts(today)
    all_states = {"공연중": 0, "휴연": 0, "예정": 0, "종료": 0, "미등록": 0}
    for st in qsum.values():
        for k, v in st.items():
            all_states[k] += v

    matched_unique, total_unique = s.matched_entity_count()
    ai_today_all = _ai_perfs(s, today, "all", "all")
    ai_today_seoul = _ai_perfs(s, today, "seoul", "all")
    missed_today_all = s.missed_perfs(today, "all", "all")
    missed_today_seoul = s.missed_perfs(today, "seoul", "all")

    # 이번 주말(토·일)에 실제로 볼 수 있는 AI 추천 공연(중복 제거)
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
        ai_today = _ai_perfs(s, today, "all", "all")
        q_ai_today = [p for p in ai_today if any(e["slug"] in [x["slug"] for x in q["top"]] for e in p["entities"])]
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
                {
                    "name": fc["name"],
                    "models": [m["name"] for m in fc["models"]],
                }
                for fc in sorted(q["first_choices"], key=lambda x: -len(x["models"]))
            ],
        })

    # AI별 1위가 갈리는지 (전체 질문 평균)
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

    # 가격 통계 (오늘 공연 중인 AI 추천 공연, KOPIS 기준)
    priced = [p for p in ai_today_all if (p.get("price_from") or 0) > 0]
    price_avg = round(sum(p["price_from"] for p in priced) / len(priced)) if priced else 0
    price_min = min((p["price_from"] for p in priced), default=0)
    price_max = max((p["price_from"] for p in priced), default=0)
    price_max_perf = max(priced, key=lambda p: p["price_from"], default=None)
    price_free = sum(1 for p in ai_today_all if p.get("price_from") == 0)
    price_unknown = sum(1 for p in ai_today_all if p.get("price_from") is None)

    # AI별 첫 선택이 가장 갈린 질문 / 가장 모인 질문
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
            "state_label": {
                "공연중": "공연중", "휴연": "오늘은 휴연", "예정": "공연 예정", "종료": "종료",
                "미등록": "KOPIS 미등록",
            }[wstate],
        }

    # 오늘 공연 중인 AI 추천 공연을 부른 질문 수
    q1 = s.question_map.get("entertainment-best-general-5")

    return {
        "today": today,
        "week": s.week,
        "measured_at": s.measured_at,
        "methodology": s.methodology,
        "question_count": len(s.questions),
        "model_count": len(s.models),
        "unique_entities": total_unique,
        "matched_entities": matched_unique,
        "unmatched_entities": total_unique - matched_unique,
        "state_totals": all_states,
        "ai_onstage_today_all": len(ai_today_all),
        "ai_onstage_today_seoul": len(ai_today_seoul),
        "missed_today_all": len(missed_today_all),
        "missed_today_seoul": len(missed_today_seoul),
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
    }


def question_findings(s: Snapshot, q: dict) -> dict:
    today = s.today
    states = {"공연중": 0, "휴연": 0, "예정": 0, "종료": 0, "미등록": 0}
    rows = []
    for e in q["top"]:
        ent = s.entities[e["slug"]]
        st = s.entity_state_on(ent, today)
        states[st] += 1
        perfs_today = s.entity_perfs_on(ent, today)
        rows.append({
            **e,
            "state": st,
            "perfs_today": perfs_today,
            "perf_ids": ent["perf_ids"],
        })
    weekend_ids: set[str] = set()
    for d in s.date_window:
        if parse_date(d).weekday() >= 5:
            for e in q["top"]:
                ent = s.entities[e["slug"]]
                for p in s.entity_perfs_on(ent, d):
                    weekend_ids.add(p["id"])
    return {
        "states": states,
        "rows": rows,
        "weekend_count": len(weekend_ids),
        "onstage_today": states["공연중"],
        "models_ok": q["models_ok"],
        "first_choices": [
            {"name": fc["name"], "models": [m["name"] for m in fc["models"]]}
            for fc in sorted(q["first_choices"], key=lambda x: -len(x["models"]))
        ],
    }
