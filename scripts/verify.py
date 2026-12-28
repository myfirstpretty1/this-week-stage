#!/usr/bin/env python3
"""레이아웃·접근성·SEO 실측 검사 (Playwright + 정적 HTML 점검).

- 폭 320 / 360 / 390 / 430 / 1280에서 가로 넘침 0 확인, 44px 터치 영역·본문 16px 확인
- 페이지 첫 HTML에 본문·title·description·canonical·og:image가 있는지 확인
- robots.txt / sitemap.xml / noindex 없음 / 비밀값 패턴 없음 확인

결과: reports/layout_report.json, reports/site_check.json
"""
from __future__ import annotations

import functools
import http.server
import json
import re
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
PORT = 4174
WIDTHS = [320, 360, 390, 430, 1280]


# 기준일은 빌드 결과(reports/build_report.json)에서 읽는다(고정 날짜 없음).
def _today() -> str:
    rep = ROOT / "reports" / "build_report.json"
    if rep.exists():
        return json.loads(rep.read_text(encoding="utf-8")).get("today", "2026-12-29")
    return "2026-12-29"


TODAY = _today()
PAGE_CHECKS = {
    "home": "/",
    "date_seoul_musical": f"/date/{TODAY}/seoul/musical/",
    "question": "/q/entertainment-best-general-5/",
    "how": "/how/",
    "scorecard": "/scorecard/",
    "region_seoul": "/region/seoul/",
    "genre_play": "/genre/play/",
    "category": "/category/events-entertainment/",
}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(DIST))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


OVERFLOW_JS = """
() => {
  const vw = window.innerWidth;
  const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    // 가로 스크롤 컨테이너 내부는 제외
    let p = el.parentElement, inScroll = false;
    while (p && p !== document.body) {
      const pcs = getComputedStyle(p);
      if (pcs.overflowX === 'auto' || pcs.overflowX === 'scroll' || pcs.overflowX === 'hidden') { inScroll = true; break; }
      p = p.parentElement;
    }
    if (inScroll) continue;
    if (r.right > vw + 1 || r.left < -1) {
      bad.push({tag: el.tagName, cls: (el.className || '').toString().slice(0, 60), left: Math.round(r.left), right: Math.round(r.right)});
      if (bad.length > 6) break;
    }
  }
  return {sw: document.documentElement.scrollWidth, iw: vw, bad};
}
"""

TAP_JS = """
() => {
  const sel = '.brand, .nav a, .chip, .btn, button, .stub-open, .qrow-go, .alt-dates a, .footer-links a, .ds-cell, .ticket-link, .tk-title a, .ai-q a, .booking-links a, .qrow-title a, .cat-rank a, .plain-row a, .breadcrumb a, .curtain-close';
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || cs.pointerEvents === 'none') continue;
    if (r.height < 44 || r.width < 24) {
      out.push({tag: el.tagName, text: (el.textContent || '').trim().slice(0, 28), h: Math.round(r.height), w: Math.round(r.width), cls: (el.className || '').toString().slice(0, 40)});
    }
  }
  return {count: out.length, total: document.querySelectorAll(sel).length, samples: out.slice(0, 12), inlineLinks: document.querySelectorAll('a').length - document.querySelectorAll(sel).length};
}
"""


def main() -> None:
    srv = serve()
    base = f"http://127.0.0.1:{PORT}"
    layout = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, path in PAGE_CHECKS.items():
            layout[name] = {}
            for w in WIDTHS:
                ctx = browser.new_context(viewport={"width": w, "height": 844 if w < 700 else 900}, device_scale_factor=1, locale="ko-KR")
                page = ctx.new_page()
                page.goto(base + path, wait_until="networkidle")
                page.wait_for_timeout(150)
                page.evaluate("document.fonts.ready")
                ov = page.evaluate(OVERFLOW_JS)
                metrics = page.evaluate("""() => ({
                    bodyFont: parseFloat(getComputedStyle(document.body).fontSize),
                    h1: document.querySelectorAll('h1').length,
                    title: document.title,
                    desc: (document.querySelector('meta[name=description]')||{}).content || '',
                    og: (document.querySelector('meta[property="og:image"]')||{}).content || '',
                    noindex: (document.querySelector('meta[name=robots]')||{}).content || '',
                    fonts: document.fonts.status,
                    textLen: document.body.innerText.length
                })""")
                tap = page.evaluate(TAP_JS) if w in (390, 1280) else None
                layout[name][str(w)] = {"overflow_x": ov["sw"] > ov["iw"] + 1, "scrollWidth": ov["sw"], "innerWidth": ov["iw"], "overflow_els": ov["bad"], "metrics": metrics, "tap": tap}
                ctx.close()
        # show page (첫 매칭 공연) 따로
        show_dir = next((d for d in sorted((DIST / "show").iterdir()) if d.is_dir()), None)
        browser.close()
    srv.shutdown()

    # ---------- static checks ----------
    site = {"pages_total": 0, "missing_title": [], "missing_desc": [], "missing_canonical": [], "missing_og": [], "short_desc": [],
            "noindex_expected": 0, "noindex_unexpected": [], "sitemap_has_noindex": [], "broken_internal": [], "h1_not_one": []}
    html_files = sorted(DIST.rglob("*.html"))
    site["pages_total"] = len(html_files)
    link_re = re.compile(r'(?:href|src)="(/[^"#?]*)')
    for f in html_files:
        rel = "/" + str(f.relative_to(DIST)).replace("index.html", "")
        txt = f.read_text(encoding="utf-8")
        if "<title>" not in txt or "<title></title>" in txt:
            site["missing_title"].append(rel)
        m = re.search(r'<meta name="description" content="([^"]*)"', txt)
        if not m:
            site["missing_desc"].append(rel)
        elif len(m.group(1)) < 50:
            site["short_desc"].append([rel, len(m.group(1))])
        if 'rel="canonical"' not in txt:
            site["missing_canonical"].append(rel)
        if 'property="og:image"' not in txt:
            site["missing_og"].append(rel)
        if re.search(r'<meta name="robots" content="[^"]*noindex', txt):
            # 빈 결과 날짜 조합 페이지(/date/...)만 의도적 noindex,follow
            if rel.startswith("/date/") and '<meta name="robots" content="noindex,follow">' in txt:
                site["noindex_expected"] += 1
            else:
                site["noindex_unexpected"].append(rel)
        # 대표적인 페이지만 링크 검사(전체는 시간 절약을 위해 표본)
        if rel.count("/") <= 3:
            for href in set(link_re.findall(txt)):
                if href.startswith("/static/") or href.startswith("/og/") or href.startswith("/ics/"):
                    target = DIST / href.lstrip("/")
                else:
                    target = DIST / href.lstrip("/") / "index.html" if href.endswith("/") else DIST / href.lstrip("/")
                if not target.exists():
                    site["broken_internal"].append([rel, href])
    site["broken_internal"] = site["broken_internal"][:40]
    site["robots"] = (DIST / "robots.txt").read_text(encoding="utf-8") if (DIST / "robots.txt").exists() else ""
    site["sitemap_urls"] = (DIST / "sitemap.xml").read_text(encoding="utf-8").count("<loc>") if (DIST / "sitemap.xml").exists() else 0
    # noindex 페이지가 sitemap에 들어가 있으면 안 된다
    sm_locs = set(re.findall(r"<loc>([^<]+)</loc>", (DIST / "sitemap.xml").read_text(encoding="utf-8"))) if (DIST / "sitemap.xml").exists() else set()
    for f in html_files:
        txt = f.read_text(encoding="utf-8")
        if '<meta name="robots" content="noindex,follow">' not in txt:
            continue
        rel = "/" + str(f.relative_to(DIST)).replace("index.html", "")
        for loc in sm_locs:
            if loc.endswith(rel):
                site["sitemap_has_noindex"].append(rel)
                break

    # 비밀값 패턴(수집 키는 저장소 어디에도 없어야 함) — 값 자체는 읽지 않고 패턴만 검사
    leak = []
    skip_dirs = {".cache", "dist", ".git", "node_modules"}
    for f in ROOT.rglob("*"):
        if not f.is_file() or any(part in skip_dirs for part in f.parts):
            continue
        if f.suffix.lower() in (".png", ".jpg", ".woff2", ".ttf", ".otf"):
            continue
        try:
            t = f.read_text(encoding="utf-8")
        except Exception:
            continue
        if re.search(r"grk_[A-Za-z0-9]{10,}", t):
            leak.append(str(f.relative_to(ROOT)))
    site["secret_pattern_hits"] = leak

    REPORTS = ROOT / "reports"
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "layout_report.json").write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
    (REPORTS / "site_check.json").write_text(json.dumps(site, ensure_ascii=False, indent=2), encoding="utf-8")

    ok_layout = all(not v["overflow_x"] for pg in layout.values() for v in pg.values())
    print("layout overflow-free:", ok_layout, "| pages:", site["pages_total"], "| missing title:", len(site["missing_title"]),
          "desc:", len(site["missing_desc"]), "og:", len(site["missing_og"]), "canonical:", len(site["missing_canonical"]),
          "| broken links:", len(site["broken_internal"]), "| secret hits:", len(site["secret_pattern_hits"]), "| sitemap:", site["sitemap_urls"],
          "| noindex(expected date-empty):", site["noindex_expected"], "unexpected:", len(site["noindex_unexpected"]),
          "in sitemap:", len(site["sitemap_has_noindex"]))
    for pg, byw in layout.items():
        for w, v in byw.items():
            if v["overflow_x"]:
                print("  OVERFLOW", pg, w, v["scrollWidth"], v["overflow_els"][:2])
            if v["tap"] and v["tap"]["count"]:
                print("  TAP<44", pg, w, v["tap"]["count"], "/", v["tap"]["total"], v["tap"]["samples"][:3])


if __name__ == "__main__":
    main()
