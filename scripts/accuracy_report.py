#!/usr/bin/env python3
"""docs/accuracy.md — 매칭·수치 검수 기록을 스냅샷에서 다시 생성한다.

실행: python3 scripts/accuracy_report.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from lib.data import Snapshot, fmt_date_ko, parse_date, WEEKDAY_KO  # noqa: E402
from lib.findings import compute_findings, compute_scorecard  # noqa: E402


def main() -> None:
    s = Snapshot(ROOT)
    f = compute_findings(s)
    sc = compute_scorecard(s, s.today)
    today = s.today
    L: list[str] = []
    a = L.append
    a(f"# 이름 매칭·수치 검수 기록 ({today} KST 기준)")
    a("")
    a(f"- 기준일: **{today} ({WEEKDAY_KO[parse_date(today).weekday()]})** — 빌드 순간의 KST 오늘 자동 계산")
    a(f"- 기준 스냅샷: GenRank.com `{s.week}주` (week_start {s.week_start}, {s.measured_at} 측정, 방법론 v{s.methodology}) · KOPIS `{s.kopis.get('snapshot_at')}`")
    a(f"- 질문 {f['question_count']}개 top10 → 60행 → 고유 엔티티 **{f['unique_entities']}편**")
    a(f"- 이번 주 AI 답변(`mentioned_by_ids`)에 1곳 이상 이름을 올린 엔티티: **{f['week_entities']}편**")
    a(f"- 최근 4주 누적 순위에만 있고 이번 주 AI 답변 0/6곳인 엔티티: **{f['cumulative_only_entities']}편** (이번 주 AI 추천에서 제외)")
    a(f"- KOPIS 공연과 연결된 엔티티: **{f['matched_entities']}편** (이번 주 AI 추천 중 {f['matched_week_entities']}편) / KOPIS 일정 미확인: **{f['unmatched_entities']}편** (이번 주 AI 언급 {f['unmatched_week_entities']}편 + 0/6 {f['unmatched_entities'] - f['unmatched_week_entities']}편)")
    a(f"- 오늘({today}) 이번 주 AI 추천 공연 중 실제 회차 확인: **{f['ai_onstage_today_all']}편** (서울 {f['ai_onstage_today_seoul']}편) · 0/6 누적 전용으로 회차 있는 공연 {f['cum_only_today_all']}편은 제외")
    a(f"- 질문 top10 60행 기준 오늘 상태: 공연중 {f['state_totals']['공연중']} · 휴연 {f['state_totals']['휴연']} · 예정 {f['state_totals']['예정']} · 종료 {f['state_totals']['종료']} · 시간표 미확인 {f['state_totals']['시간표 미확인']} · KOPIS 일정 미확인 {f['state_totals']['미등록']}")
    a(f"- 이번 주 AI 추천 고유 {f['week_entities']}편 상태: 공연중 {f['week_state_totals']['공연중']} · 휴연 {f['week_state_totals']['휴연']} · 예정 {f['week_state_totals']['예정']} · 종료 {f['week_state_totals']['종료']} · KOPIS 일정 미확인 {f['week_state_totals']['미등록']}")
    a(f"- 공휴일(HOL 회차 적용): {', '.join(f['holiday_dates']) if f['holiday_dates'] else '없음'}")
    a("")
    a("## 1. 판정 규칙")
    a("1. `src/lib/naming.py` — 정규화: NFKC → 소문자 → 괄호·대괄호 안 수식어 반복 제거 → 공백·문장부호 제거.")
    a("2. `data/aliases.csv`의 승인 별칭(사람이 확인)만 추가로 잇는다. 대괄호가 포함된 별칭은 괄호 안(지역 등)까지 같아야 한다.")
    a("3. `alias_only`가 있는 엔티티(겨울왕국 한국 초연, 가족뮤지컬 산타와 빈양말)는 지정한 별칭만 쓴다(지역별 동명 공연과 섞지 않음).")
    a("4. 자동 유사도(퍼지) 매칭은 하지 않는다. 이어지지 않으면 ‘KOPIS 일정 미확인’으로 표시하고 KOPIS·네이버 공식 검색 링크와 사유 태그를 붙인다.")
    a("5. **이번 주 AI 추천 = 질문 top10 엔티티 중 이번 주 AI 답변(`mentioned_by_ids`) 1곳 이상.** 0/6곳인 엔티티는 최근 4주 누적 순위 전용으로 따로 표시하고 이번 주 AI 추천·관람 가능 집계에서 제외한다.")
    a("6. 상태: 날짜 + KOPIS `dtguidance` 회차 — 기간 안+그 날 회차 있음=공연중, 기간 안+회차 없음=휴연, 시작 전=예정, 종료 후=종료, 기간 안+`dtguidance` 없음=시간표 미확인(보류), 이어지는 공연 없음=KOPIS 일정 미확인.")
    a("7. **대한민국 공휴일에는 `HOL(...)` 회차를 요일 회차보다 우선 적용**한다(공휴일 회차가 없으면 요일 회차). `HOL(16:00)`만 있는 공연은 공휴일에만 공연한다.")
    a("8. 성적표 총점 = 관람 가능 ÷ (관람 가능 + 휴연 + 공연 예정 + 종료) × 100. KOPIS 일정 미확인은 관람 불가로 세지 않고 분모에서 제외.")
    a("")
    a("## 2. 이어진 엔티티 (26편) — KOPIS 공연명·오늘 상태")
    for ent in sorted([e for e in s.entities.values() if e["perf_ids"]], key=lambda e: (0 if e["is_this_week"] else 1, e["primary"]["rank"], e["name"])):
        l = ent["primary"]
        st = s.entity_state_on(ent, today)
        flag = f"이번 주 AI {l['ai_mentioned']}/{l['ai_answered']}곳" if ent["is_this_week"] else f"이번 주 AI 0/{l['ai_answered']}곳 · 최근 4주 누적 순위 전용"
        a(f"### {ent['name']} — 오늘: {s.entity_state_label(st)}")
        a(f"- 질문: {l['question_text']} (순위 {l['rank']}, 최근 4주 {l['mentions']}/{l['of']}편, {flag}) · 매칭 방식: {ent['match_type']} · 출처: GenRank.com")
        for pid in ent["perf_ids"]:
            p = s.perf_map[pid]
            a(f"  - `{pid}` {p['name']} · {p['venue_name']} · {p['region_name']} · {p['start']}~{p['end']} · 오늘: {s.day_state_label(p, today)} · 오늘 회차: {s.time_on(p, today) or '—'}")
        a("")
    a("## 3. 최근 4주 누적 순위 전용 (이번 주 AI 0/6곳) — 8편")
    a("| 엔티티 | 질문 순위 | 최근 4주 | 이번 주 AI | KOPIS 연결 |")
    a("|---|---|---|---|---|")
    for ent in sorted([e for e in s.entities.values() if not e["is_this_week"]], key=lambda e: (-e["primary"]["mentions"], e["primary"]["rank"])):
        l = ent["primary"]
        a(f"| {ent['name']} | {l['question_text']} {l['rank']}위 | {l['mentions']}/{l['of']} | 0/{l['ai_answered']} | {', '.join(ent['perf_ids']) or '일정 미확인'} |")
    a("")
    a("## 4. KOPIS 일정 미확인 — 28편")
    a("| 엔티티 | 질문·순위 | 최근 4주 | 이번 주 AI | 사유 태그 | KOPIS 검색 | 네이버 검색 |")
    a("|---|---|---|---|---|---|---|")
    for u in f["unmatched_rows"]:
        a(f"| {u['name']} | {u['question_text']} {u['rank']}위 | {u['mentions']}/{u['of']} | {u['ai_mentioned']}/{u['ai_answered']} | {u['kind']} | [검색]({u['kopis_search']}) | [검색]({u['naver_search']}) |")
    a("")
    a(f"## 5. AI 헛추천 성적표 — {sc['date_label']} 기준")
    a("| 순위 | AI | 추천(중복 제거) | 관람 가능 | 휴연 | 예정 | 종료 | 일정 미확인 | 검증 | 총점 |")
    a("|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in sc["rows"]:
        a(f"| {r['rank']} | {r['name']} | {r['recommended']} | {r['ok']} | {r['off']} | {r['upcoming']} | {r['ended']} | {r['unknown']} | {r['verified']} | {r['score']} |")
    t = sc["totals"]
    a(f"|  | **6곳 합계** | {t['recommended']} | {t['ok']} | {t['off']} | {t['upcoming']} | {t['ended']} | {t['unknown']} | {t['verified']} | **{t['score']}** |")
    a("")
    out = ROOT / "docs" / "accuracy.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"[accuracy] wrote {out} ({len(L)} lines)")


if __name__ == "__main__":
    main()
