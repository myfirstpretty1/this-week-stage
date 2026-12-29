"""이번 주 무대 — 라이브러리 단위 테스트 (표준 unittest).

실행: python3 -m unittest discover -s tests -v
빌드 산출물(dist/) 검사는 python3 scripts/build.py 를 먼저 실행해야 합니다.
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import json  # noqa: E402

from lib.data import Snapshot, fmt_date_ko, parse_schedule  # noqa: E402
from lib.findings import compute_findings, compute_scorecard  # noqa: E402
from lib.ics import build_ics  # noqa: E402
from lib.kst import is_kr_holiday, kst_today_str, resolve_today  # noqa: E402
from lib.naming import build_alias_index, match_kind, norm, norm_full  # noqa: E402
from lib.textclean import clean_excerpt  # noqa: E402

# 날짜에 따라 달라지는 수치 검증은 2026-12-29(화) 기준으로 고정한다.
# (빌드는 SITE_TODAY 없이도 KST 오늘을 자동 계산한다 — test_today_is_kst_auto 참고)
FIXED_TODAY = "2026-12-29"


class NamingTest(unittest.TestCase):
    def test_norm_nested_bracket(self):
        self.assertEqual(norm("꽃의 비밀 [서울 (앵콜) ]"), "꽃의비밀")
        self.assertEqual(norm("레베카 (뮤지컬)"), norm("레베카 [서울]"))

    def test_alias_only_strict(self):
        rows = [{"entity_slug": "gw", "entity_name": "겨울왕국 (뮤지컬 한국 초연)",
                 "kopis_name": "겨울왕국 [서울]", "match_type": "alias_only"}]
        idx = build_alias_index(rows)
        self.assertEqual(match_kind("gw", "겨울왕국 (뮤지컬 한국 초연)", "겨울왕국 [서울]", idx), "alias")
        self.assertIsNone(match_kind("gw", "겨울왕국 (뮤지컬 한국 초연)", "겨울왕국 [성남]", idx))
        self.assertIsNone(match_kind("gw", "겨울왕국 (뮤지컬 한국 초연)", "겨울왕국 [수원]", idx))

    def test_alias_plus_exact(self):
        idx = build_alias_index([])
        self.assertEqual(match_kind("x", "스위니토드", "스위니토드 (SWEENEY TODD)", idx), "exact")
        self.assertIsNone(match_kind("x", "오페라의 유령 (뮤지컬)", "오페라의 유령 40주년 스페셜 시즌", idx))

    def test_norm_full_keeps_brackets(self):
        self.assertNotEqual(norm_full("겨울왕국 [서울]"), norm_full("겨울왕국 [성남]"))


class ScheduleTest(unittest.TestCase):
    def test_range_and_single(self):
        s = parse_schedule("화요일 ~ 금요일(19:30), 토요일 ~ 일요일(14:00,17:00), HOL(14:00,17:00)")
        self.assertEqual(s["월"], [])
        self.assertEqual(s["화"], ["19:30"])
        self.assertEqual(s["금"], ["19:30"])
        self.assertEqual(s["일"], ["14:00", "17:00"])
        self.assertEqual(s["HOL"], ["14:00", "17:00"])

    def test_holiday_only_schedule_is_parsed(self):
        s = parse_schedule("HOL(16:00)")
        self.assertIsNotNone(s)
        self.assertEqual(s["HOL"], ["16:00"])
        self.assertEqual(s["금"], [])

    def test_none_when_empty(self):
        self.assertIsNone(parse_schedule(""))
        self.assertIsNone(parse_schedule(None))

    def test_mixed(self):
        s = parse_schedule("월요일(20:00), 수요일(16:00,20:00), 목요일 ~ 금요일(20:00), 토요일 ~ 일요일(14:00,18:00)")
        self.assertEqual(s["월"], ["20:00"])
        self.assertEqual(s["목"], ["20:00"])
        self.assertEqual(s["토"], ["14:00", "18:00"])
        self.assertEqual(s["HOL"], [])


class HolidayTest(unittest.TestCase):
    def test_kr_holidays(self):
        self.assertTrue(is_kr_holiday("2027-01-01"))   # 신정
        self.assertTrue(is_kr_holiday("2026-12-25"))   # 성탄절
        self.assertFalse(is_kr_holiday("2026-12-31"))
        self.assertFalse(is_kr_holiday("2026-12-29"))

    def test_resolve_today_kst_auto_and_clamp(self):
        window = ["2026-12-28", "2026-12-29", "2026-12-30"]
        self.assertEqual(resolve_today(window, "2026-12-29"), ("2026-12-29", False))
        self.assertEqual(resolve_today(window, "2030-01-01"), ("2026-12-30", True))
        self.assertEqual(resolve_today(window, "2020-01-01"), ("2026-12-28", True))
        # 덮어쓰기가 없으면 KST 오늘 — 주간 창 안이면 그대로, 밖이면 보정
        today, clamped = resolve_today(window, None)
        kst = kst_today_str()
        if window[0] <= kst <= window[-1]:
            self.assertEqual(today, kst)
            self.assertFalse(clamped)
        else:
            self.assertTrue(clamped)


class ExcerptCleanTest(unittest.TestCase):
    def test_markdown_link_and_utm_removed(self):
        raw = "…kr/product/4712?utm_source=openai)) - 〈죽여주는 이야기〉 — 관객 참여가 있는 블랙코미디 예요. " \
              "([nol.yanolja.com](https://nol.yanolja.com/ticket/products/26003518?utm_source=openai))…"
        out = clean_excerpt(raw)
        self.assertEqual(out, "… 〈죽여주는 이야기〉 — 관객 참여가 있는 블랙코미디 예요. …")
        self.assertNotIn("http", out)
        self.assertNotIn("utm_source", out)
        self.assertNotIn("](", out)

    def test_truncated_link_removed(self):
        raw = "…pose/Propose.asp?utm_source=openai)) - 〈해밀턴〉 — 좋아요. " \
              "([sejongpac.or.kr](https://www.sejongpac.or.kr/porta…"
        self.assertEqual(clean_excerpt(raw), "… 〈해밀턴〉 — 좋아요.")

    def test_markdown_label_kept_and_plain_prose_untouched(self):
        out = clean_excerpt("[서울재즈페스티벌](https://www.seouljazz.co.kr/notice) 재즈뿐 아니라 팝·록까지 좋아요.")
        self.assertEqual(out, "서울재즈페스티벌 재즈뿐 아니라 팝·록까지 좋아요.")
        prose = "2027년 1월 9~31일, 강원 화천 얼음낚시 (가족여행 추천). 11.27 ~ 12.26"
        self.assertEqual(clean_excerpt(prose), prose)

    def test_markdown_syntax_cleaned(self):
        self.assertEqual(clean_excerpt("**굵게** 그리고 `코드`"), "굵게 그리고 코드")
        self.assertEqual(clean_excerpt("축제명 --- --- --- 화천 산천어축제"), "축제명 화천 산천어축제")
        self.assertEqual(clean_excerpt("[1, 2] 대극장 추천"), "대극장 추천")


class SnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.dict(os.environ, {"SITE_TODAY": FIXED_TODAY}):
            cls.s = Snapshot(ROOT)

    def test_snapshot_modes(self):
        self.assertIn(self.s.genrank_mode, ("live", "demo"))
        self.assertEqual(self.s.week, "2026-53")
        self.assertGreater(len(self.s.questions), 0)
        self.assertGreater(len(self.s.perfs), 0)

    def test_today_is_kst_auto(self):
        # SITE_TODAY 를 주지 않으면 빌드 시점의 KST 오늘을 자동 계산한다(주간 창 밖이면 보정)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SITE_TODAY", None)
            sd = Snapshot(ROOT)
        kst = kst_today_str()
        if sd.date_window[0] <= kst <= sd.date_window[-1]:
            self.assertEqual(sd.today, kst)
            self.assertFalse(sd.today_clamped)
        self.assertIn(sd.today, sd.date_window)
        # 테스트 기준일 고정값
        self.assertEqual(self.s.today, FIXED_TODAY)
        self.assertEqual(fmt_date_ko(self.s.today), "12월 29일(화)")
        with mock.patch.dict(os.environ, {"SITE_TODAY": "2026-12-28"}):
            self.assertEqual(Snapshot(ROOT).today, "2026-12-28")

    def test_runs_on_uses_weekday_schedule(self):
        pid = "PF302516"  # 레베카 [서울]: 월 휴연, 토 공연
        if pid in self.s.perf_map:
            p = self.s.perf_map[pid]
            self.assertFalse(self.s.runs_on(p, "2026-12-28"))  # 월
            self.assertTrue(self.s.runs_on(p, "2027-01-02"))   # 토
            self.assertEqual(self.s.time_on(p, "2027-01-02"), "14:00, 19:00")
            self.assertEqual(self.s.day_state_label(p, "2026-12-28"), "휴연")

    def test_holiday_schedule_overrides_weekday(self):
        # 레베카: 금요일 14:30,19:30 → 공휴일(성탄절 2026-12-25 · 신정 2027-01-01)은 HOL 14:00,19:00
        p = self.s.perf_map["PF302516"]
        self.assertEqual(self.s.time_on(p, "2026-12-25"), "14:00, 19:00")
        self.assertEqual(self.s.time_on(p, "2026-12-18"), "14:30, 19:30")
        self.assertEqual(self.s.time_on(p, "2027-01-01"), "14:00, 19:00")
        # HOL(16:00)만 있는 공연(신년음악회)은 2027-01-01 공휴일에만 공연
        h = self.s.perf_map["PF307091"]
        self.assertTrue(self.s.runs_on(h, "2027-01-01"))
        self.assertEqual(self.s.time_on(h, "2027-01-01"), "16:00")
        self.assertFalse(self.s.runs_on(h, "2026-12-31"))

    def test_time_unknown_is_separate_state(self):
        # dtguidance 가 비어 있는 14편은 ‘시간표 미확인(04)’ — 공연중으로 세지 않음
        unknown = [p for p in self.s.perfs if not p["time_known"]]
        self.assertEqual(len(unknown), 14)
        u = self.s.perf_map["PF175093"]
        self.assertEqual(self.s.state_on(u, self.s.today), "04")
        self.assertEqual(self.s.day_state_label(u, self.s.today), "시간표 미확인")
        self.assertFalse(self.s.runs_on(u, self.s.today))
        listed_ids = {p["id"] for p in self.s.filter_perfs(self.s.today, "all", "all")}
        self.assertNotIn("PF175093", listed_ids)
        self.assertIn("PF175093", {p["id"] for p in self.s.unknown_time_perfs(self.s.today, "all", "all")})

    def test_this_week_mentions_separate_from_4week_ranking(self):
        # 0/6 언급 공연(연극라면·산타와 빈양말·소맥거핀 등)은 이번 주 AI 추천이 아니다
        zero_names = {"라면 (연극)", "가족뮤지컬 산타와 빈양말", "소맥거핀 : 찰칵! 세계여행", "워터밤 (WATERBOMB)"}
        zero_ents = {e["name"] for e in self.s.entities.values() if not e["is_this_week"]}
        self.assertTrue(zero_names <= zero_ents)
        self.assertEqual(len(zero_ents), 8)
        self.assertEqual(sum(1 for e in self.s.entities.values() if e["is_this_week"]), 46)
        # 어떤 날짜에서도 is_ai 공연은 이번 주 언급(ai_mentioned>0) 엔티티만 가진다
        for d in self.s.date_window:
            for p in self.s.perfs:
                if not self.s.runs_on(p, d):
                    continue
                if p["is_ai"]:
                    self.assertTrue(p["week_entities"], p["id"])
                    for pe in p["week_entities"]:
                        self.assertGreater(self.s.entities[pe["slug"]]["ai_mentioned_max"], 0)
                else:
                    for pe in p["entities"]:
                        self.assertEqual(self.s.entities[pe["slug"]]["ai_mentioned_max"], 0)
            ai_ids = {p["id"] for p in self.s.filter_perfs(d, "all", "all") if p["is_ai"]}
            self.assertNotIn("PF170941", ai_ids)  # 연극라면
        # 2026-12-29(화)에는 0/6 전용 3편이 기간 안·회차 있음 → 누적 전용으로 분리
        cum = self.s.cumulative_perfs("2026-12-29", "seoul", "all")
        self.assertEqual({p["id"] for p in cum}, {"PF170941", "PF302780", "PF303978"})
        for p in cum:
            self.assertFalse(p["is_ai"])
            self.assertTrue(p["is_cumulative_only"])

    def test_findings_consistent(self):
        f = compute_findings(self.s)
        self.assertEqual(f["unique_entities"], len(self.s.entities))
        self.assertEqual(f["unique_entities"], 54)
        self.assertEqual(f["week_entities"], 46)
        self.assertEqual(f["cumulative_only_entities"], 8)
        self.assertEqual(f["week_entities"] + f["cumulative_only_entities"], f["unique_entities"])
        self.assertEqual(f["matched_entities"] + f["unmatched_entities"], f["unique_entities"])
        self.assertEqual(f["matched_week_entities"] + f["unmatched_week_entities"], f["week_entities"])
        self.assertEqual(sum(f["state_totals"].values()), len(self.s.questions) * 10)
        self.assertEqual(sum(f["week_state_totals"].values()), f["week_entities"])
        # 상태 합은 이번 주 언급 엔티티(고유 46편) 기준, 공연 편수는 KOPIS 공연 행 기준
        ent_onstage = sum(1 for e in self.s.entities.values() if e["is_this_week"] and self.s.entity_state_on(e, self.s.today) == "공연중")
        self.assertEqual(f["week_state_totals"]["공연중"], ent_onstage)
        self.assertEqual(f["ai_onstage_today_all"], len([p for p in self.s.filter_perfs(self.s.today, "all", "all") if p["is_ai"]]))
        self.assertGreaterEqual(f["ai_onstage_today_all"], f["week_state_totals"]["공연중"])
        self.assertLessEqual(f["ai_onstage_today_seoul"], f["ai_onstage_today_all"])
        # 오늘(12-29) 서울 16편 · 전국 18편 (0/6 3편 제외 후)
        self.assertEqual(f["ai_onstage_today_seoul"], 16)
        self.assertEqual(f["ai_onstage_today_all"], 18)
        self.assertEqual(f["cum_only_today_all"], 3)
        self.assertEqual(f["unknown_time_today_all"], 14)

    def test_price_label_none(self):
        self.assertEqual(self.s.price_label({"price_from": None}), "가격 확인 필요")
        self.assertEqual(self.s.price_label({"price_from": 0}), "무료")
        self.assertEqual(self.s.price_label({"price_from": 50000}), "50,000원~")

    def test_no_raw_markdown_in_snapshot_excerpts(self):
        n = 0
        for q in self.s.questions:
            for e in q["top"]:
                ex = e.get("excerpt", "")
                n += 1
                self.assertNotRegex(ex, r"https?://|www\.|\]\(|utm_source|[api]\.(?:kr|com|org)/")
        self.assertGreater(n, 0)

    def test_ics(self):
        perf = self.s.perfs[0]
        text = build_ics(perf, self.s.today, "", "https://example.test")
        self.assertIn("BEGIN:VCALENDAR", text)
        self.assertIn("DTSTART", text)
        self.assertIn("SUMMARY:", text)


class ScorecardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Snapshot(ROOT)

    def test_scorecard_sums_and_ranking(self):
        sc = compute_scorecard(self.s, "2026-12-29")
        self.assertEqual(len(sc["rows"]), 6)
        self.assertEqual(sc["date_label"], "12월 29일(화)")
        self.assertFalse(sc["is_holiday"])
        seen_zero = {e["slug"] for e in self.s.entities.values() if not e["is_this_week"]}
        for r in sc["rows"]:
            self.assertEqual(r["recommended"], r["ok"] + r["off"] + r["upcoming"] + r["ended"] + r["unknown"])
            self.assertEqual(r["verified"], r["ok"] + r["off"] + r["upcoming"] + r["ended"])
            self.assertEqual(r["recommended"], r["verified"] + r["unknown"])
            if r["verified"]:
                self.assertEqual(r["score"], round(r["ok"] * 100 / r["verified"], 1))
            else:
                self.assertIsNone(r["score"])
            # 0/6 언급 엔티티는 성적표 추천에 절대 들어가지 않는다
            self.assertFalse(set(r["entities"]) & seen_zero)
        # 합계 일치
        tot = sc["totals"]
        for k in ("recommended", "ok", "off", "upcoming", "ended", "unknown", "verified"):
            self.assertEqual(tot[k], sum(r[k] for r in sc["rows"]))
        self.assertEqual(tot["ok"], 46)
        self.assertEqual(tot["verified"], 52)
        self.assertEqual(tot["score"], 88.5)
        self.assertEqual(tot["union"], 46)
        # 순위는 총점 내림차순
        scores = [r["score"] for r in sc["rows"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(sc["rows"][0]["rank"], 1)
        # 질문별 매트릭스의 rec 은 해당 질문 top10에서 그 AI가 이름을 올린 수와 같다
        for qm in sc["question_matrix"]:
            q = self.s.question_map[qm["slug"]]
            for i, c in enumerate(qm["cells"]):
                self.assertEqual(c["rec"], sum(
                    1 for e in q["top"] if self.s.models[i]["model_id"] in (e.get("mentioned_by_ids") or [])
                ))
                self.assertLessEqual(c["verified"], c["rec"])

    def test_scorecard_recomputes_on_other_dates_and_holiday(self):
        sc_hol = compute_scorecard(self.s, "2027-01-01")
        self.assertTrue(sc_hol["is_holiday"])
        sc_sat = compute_scorecard(self.s, "2027-01-02")
        self.assertFalse(sc_sat["is_holiday"])
        # 날짜가 바뀌면 점수가 실제로 달라진다(같은 추천, 다른 회차)
        self.assertNotEqual([r["ok"] for r in sc_hol["rows"]], [r["ok"] for r in compute_scorecard(self.s, "2026-12-28")["rows"]])


class BuildOutputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dist = ROOT / "dist"
        if not cls.dist.exists():
            raise unittest.SkipTest("dist 없음 — python3 scripts/build.py 먼저 실행")
        rep_path = ROOT / "reports" / "build_report.json"
        cls.built_today = json.loads(rep_path.read_text(encoding="utf-8"))["today"] if rep_path.exists() else FIXED_TODAY
        with mock.patch.dict(os.environ, {"SITE_TODAY": cls.built_today}):
            cls.s = Snapshot(ROOT)
        cls.html = (cls.dist / "index.html").read_text(encoding="utf-8")
        cls.robots = (cls.dist / "robots.txt").read_text(encoding="utf-8")
        cls.sitemap = (cls.dist / "sitemap.xml").read_text(encoding="utf-8")

    def test_home_outputs(self):
        html = self.html
        self.assertIn("출처", html)
        self.assertIn("GenRank.com", html)
        self.assertIn('property="og:image"', html)
        self.assertIn('rel="canonical"', html)
        self.assertIn("AI 헛추천 성적표", html)
        self.assertIn("KOPIS 일정 미확인", html)
        self.assertIn(fmt_date_ko(self.s.today), html)
        self.assertIn(f"기준일 <b>{fmt_date_ko(self.s.today)}</b> KST(오늘)", html)
        self.assertNotIn("미등록", html)
        self.assertNotIn("noindex", html)
        self.assertIn("Sitemap:", self.robots)
        self.assertTrue((self.dist / "robots.txt").exists())
        self.assertTrue((self.dist / "sitemap.xml").exists())
        # 비밀키 패턴이 HTML에 없어야 한다
        self.assertNotRegex(html, r"grk_[A-Za-z0-9]{10,}")

    def test_zero_mention_not_in_ai_tickets_but_labelled_separately(self):
        html = self.html
        a = html.find('id="tickets"')
        b = html.find('id="cumulative"')
        c = html.find('id="time-unknown"')
        self.assertGreater(a, 0)
        self.assertGreater(b, a)
        main_tickets = html[a:b]
        cum_block = html[b:c if c > 0 else b + 5000]
        for nm in ("연극라면", "소맥거핀", "산타와 빈양말"):
            self.assertNotIn(nm, main_tickets)
            self.assertIn(nm, cum_block)
        self.assertIn("이번 주 AI 0/", cum_block)
        self.assertIn("이번 주 AI 추천에서 뺀 무대", cum_block)

    def test_empty_combos_noindex_and_sitemap_excluded(self):
        # 0편 조합 페이지는 noindex,follow + sitemap 제외, 결과 있는 조합은 index
        sn = self.s
        sm = set(re.findall(r"<loc>([^<]+)</loc>", self.sitemap))
        base = sn.base_url
        checked_empty = checked_full = 0
        for d in sn.date_window:
            for r in [{"slug": "all"}] + sn.regions:
                for g in sn.genres:
                    ai = [p for p in sn.filter_perfs(d, r["slug"], g["slug"]) if p["is_ai"]]
                    page = self.dist / "date" / d / r["slug"] / g["slug"] / "index.html"
                    self.assertTrue(page.exists(), page)
                    html = page.read_text(encoding="utf-8")
                    url = f"{base}/date/{d}/{r['slug']}/{g['slug']}/"
                    if not ai:
                        checked_empty += 1
                        self.assertIn('<meta name="robots" content="noindex,follow">', html)
                        self.assertNotIn(url, sm)
                    else:
                        checked_full += 1
                        self.assertNotIn("noindex", html)
                        self.assertIn(url, sm)
        self.assertGreater(checked_empty, 500)
        self.assertGreater(checked_full, 30)
        # 날짜 페이지가 아닌 곳(홈·질문·공연·방법·성적표)에는 noindex 메타가 없음 (how 페이지는 설명 문구로만 언급)
        for rel in ("index.html", "q/entertainment-best-general-5/index.html", "how/index.html", "scorecard/index.html"):
            self.assertNotIn('<meta name="robots" content="noindex', (self.dist / rel).read_text(encoding="utf-8"))

    def test_scorecard_pages_and_holiday_output(self):
        sc_today = (self.dist / "scorecard" / "index.html").read_text(encoding="utf-8")
        self.assertIn("AI 헛추천 성적표", sc_today)
        self.assertIn(fmt_date_ko(self.s.today), sc_today)
        self.assertIn("100.0", sc_today)
        for d in self.s.date_window:
            if d == self.s.today:
                continue
            p = self.dist / "scorecard" / d / "index.html"
            self.assertTrue(p.exists(), p)
            self.assertIn("AI 헛추천 성적표", p.read_text(encoding="utf-8"))
        # 2027-01-01(신정) 페이지에는 HOL 회차 표시
        hol_page = (self.dist / "date" / "2027-01-01" / "all" / "all" / "index.html").read_text(encoding="utf-8")
        self.assertIn("공휴일 HOL 회차", hol_page)
        self.assertIn("1.1 14:00, 19:00", hol_page)  # 레베카 [서울] HOL 회차
        # 날짜가 다른 페이지의 회차 표시는 ‘오늘’이 아니라 그 날짜(1.2)로
        other = (self.dist / "date" / "2027-01-02" / "seoul" / "all" / "index.html").read_text(encoding="utf-8")
        self.assertIn("1.2 14:00, 19:00", other)
        self.assertNotIn("오늘 14:00", other)

    def test_no_secret_leaks_anywhere(self):
        pat = re.compile(r"grk_[A-Za-z0-9]{10,}")
        hits = []
        for f in ROOT.rglob("*"):
            if not f.is_file() or any(part in {".git", ".cache", "node_modules"} for part in f.parts):
                continue
            if f.suffix.lower() in (".png", ".jpg", ".woff2", ".ttf", ".otf", ".ico"):
                continue
            try:
                t = f.read_text(encoding="utf-8")
            except Exception:
                continue
            if pat.search(t):
                hits.append(str(f.relative_to(ROOT)))
        self.assertEqual(hits, [])
        # dist HTML 전수 검사
        for f in self.dist.rglob("*.html"):
            t = f.read_text(encoding="utf-8")
            self.assertIsNone(pat.search(t), f)
            self.assertNotIn("KOPIS_SERVICE_KEY=", t)
            self.assertNotIn("GENRANK_API_KEY=", t)


class GenRankClientTest(unittest.TestCase):
    """src/lib/genrank.py — GenRank.com API v2 클라이언트가 6개 경로를 정확히 부르는지(네트워크 없이)."""

    def _client(self):
        from lib.genrank import GenRankClient
        import tempfile
        c = GenRankClient("test-key", cache_dir=Path(tempfile.mkdtemp()))
        calls = []

        def fake(url, headers):
            calls.append((url, headers))
            return 200, {"runs": [], "questions": [], "results": [], "entities": [], "points": [],
                         "rankings": [], "surfaces": [], "rows": [], "models": []}, {}

        c._http_get_json = fake
        return c, calls

    def test_six_routes_and_auth_language(self):
        c, calls = self._client()
        c.runs(weeks=3)
        c.category_questions("events-entertainment", limit=200)
        c.question_results(["a-slug", "b-slug"])
        c.question_history("a-slug", weeks=4)
        c.category_rankings("events-entertainment", limit=10)
        c.category_matrix("events-entertainment", limit=15)
        urls = [u for u, _ in calls]
        self.assertTrue(urls[0].startswith("https://www.genrank.com/api/v2/runs?"))
        self.assertTrue(urls[1].startswith("https://www.genrank.com/api/v2/categories/events-entertainment/questions?"))
        self.assertTrue(urls[2].startswith("https://www.genrank.com/api/v2/questions/results?"))
        self.assertIn("slugs=a-slug%2Cb-slug", urls[2])
        self.assertTrue(urls[3].startswith("https://www.genrank.com/api/v2/questions/a-slug/history?"))
        self.assertTrue(urls[4].startswith("https://www.genrank.com/api/v2/categories/events-entertainment/rankings?"))
        self.assertTrue(urls[5].startswith("https://www.genrank.com/api/v2/categories/events-entertainment/matrix?"))
        for u, h in calls:
            self.assertIn("language=ko", u)
            self.assertEqual(h.get("Authorization"), "Bearer test-key")

    def test_latest_completed_week_skips_running(self):
        c, _ = self._client()
        c._http_get_json = lambda url, headers: (200, {"runs": [
            {"week_start": "2026-12-20", "scope": "national", "status": "completed"},
            {"week_start": "2026-12-27", "scope": "national", "status": "completed"},
            {"week_start": "2027-01-03", "scope": "national", "status": "running"},
            {"week_start": "2026-12-27", "scope": "regional", "status": "completed"},
        ]}, {})
        self.assertEqual(c.latest_completed_week()["week_start"], "2026-12-27")


if __name__ == "__main__":
    unittest.main()
