"""이번 주 무대 — 라이브러리 단위 테스트 (표준 unittest).

실행: python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from lib.data import Snapshot, parse_schedule  # noqa: E402
from lib.findings import compute_findings  # noqa: E402
from lib.ics import build_ics  # noqa: E402
from lib.naming import build_alias_index, match_kind, norm, norm_full  # noqa: E402
from lib.textclean import clean_excerpt  # noqa: E402


class NamingTest(unittest.TestCase):
    def test_norm_nested_bracket(self):
        self.assertEqual(norm("꽃의 비밀 [서울 (앵콜) ]"), "꽃의비밀")
        self.assertEqual(norm("레베카 (뮤지컬)"), norm("레베카 [서울]"))

    def test_alias_only_strict(self):
        rows = [{"entity_slug": "gw", "entity_name": "겨울왕국 (뮤지컬 한국 초연)",
                 "kopis_name": "겨울왕국 [서울]", "match_type": "alias_only"}]
        idx = build_alias_index(rows)
        self.assertEqual(match_kind("gw", "겨울왕국 (뮤지컬 한국 초연)", "겨울왕국 [서울]", idx), "alias")
        # 같은 이름의 지역 공연은 이어지면 안 된다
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

    def test_none_when_no_weekday(self):
        self.assertIsNone(parse_schedule("HOL(16:00)"))
        self.assertIsNone(parse_schedule(""))

    def test_mixed(self):
        s = parse_schedule("월요일(20:00), 수요일(16:00,20:00), 목요일 ~ 금요일(20:00), 토요일 ~ 일요일(14:00,18:00)")
        self.assertEqual(s["월"], ["20:00"])
        self.assertEqual(s["목"], ["20:00"])
        self.assertEqual(s["토"], ["14:00", "18:00"])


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
        cls.s = Snapshot(ROOT)

    def test_snapshot_modes(self):
        self.assertIn(self.s.genrank_mode, ("live", "demo"))
        self.assertEqual(self.s.week, "2026-53")
        self.assertEqual(self.s.today, "2026-12-28")
        self.assertGreater(len(self.s.questions), 0)
        self.assertGreater(len(self.s.perfs), 0)

    def test_runs_on_uses_weekday_schedule(self):
        # 레베카 [서울]은 월요일 휴연, 토요일 공연
        pid = "PF302516"
        if pid in self.s.perf_map:
            p = self.s.perf_map[pid]
            self.assertFalse(self.s.runs_on(p, "2026-12-28"))  # 월
            self.assertTrue(self.s.runs_on(p, "2027-01-02"))   # 토
            self.assertEqual(self.s.time_on(p, "2027-01-02"), "14:00, 19:00")
            self.assertEqual(self.s.day_state_label(p, "2026-12-28"), "휴연")

    def test_findings_consistent(self):
        f = compute_findings(self.s)
        self.assertEqual(f["unique_entities"], len(self.s.entities))
        self.assertEqual(f["matched_entities"] + f["unmatched_entities"], f["unique_entities"])
        self.assertEqual(sum(f["state_totals"].values()), len(self.s.questions) * 10)
        self.assertEqual(f["ai_onstage_today_all"], f["state_totals"]["공연중"])
        self.assertLessEqual(f["ai_onstage_today_seoul"], f["ai_onstage_today_all"])

    def test_price_label_none(self):
        self.assertEqual(self.s.price_label({"price_from": None}), "가격 확인 필요")
        self.assertEqual(self.s.price_label({"price_from": 0}), "무료")
        self.assertEqual(self.s.price_label({"price_from": 50000}), "50,000원~")

    def test_no_raw_markdown_in_snapshot_excerpts(self):
        # 스냅샷(live.json) 원문에 날것 마크다운이 있어도 로더가 정리해 화면에는 깨끗한 발췌만 간다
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


class BuildOutputTest(unittest.TestCase):
    def test_dist_outputs(self):
        dist = ROOT / "dist"
        if not dist.exists():
            self.skipTest("dist 없음 — python3 scripts/build.py 먼저 실행")
        html = (dist / "index.html").read_text(encoding="utf-8")
        self.assertIn("출처", html)
        self.assertIn("GenRank.com", html)
        self.assertIn('property="og:image"', html)
        self.assertIn('rel="canonical"', html)
        self.assertTrue((dist / "robots.txt").exists())
        self.assertTrue((dist / "sitemap.xml").exists())
        self.assertNotIn("noindex", html)
        # API 키 패턴이 HTML에 없어야 한다
        self.assertNotRegex(html, r"grk_[A-Za-z0-9]{10,}")


if __name__ == "__main__":
    unittest.main()
