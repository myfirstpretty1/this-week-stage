#!/usr/bin/env python3
"""빌드 결과(로컬 dist 또는 --base 라이브 URL)를 Playwright로 찍는다.

- 데스크톱(1280) · 모바일(390) · AI 헛추천 성적표 · 커튼 오버레이 · 빈 결과 화면
- 저장 위치: downloads/GenRank-개발트랙/mvp_screenshots/ (+ --repo-dir docs/screenshots)
- 서버는 --base 를 주지 않으면 스크립트가 끝나면 함께 종료된다.

실행:
  LD_LIBRARY_PATH=... python3 scripts/screenshot.py                       # 로컬 dist
  LD_LIBRARY_PATH=... python3 scripts/screenshot.py --base https://this-week-stage.vercel.app --tag live
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OUT = ROOT.parents[1] / "downloads" / "GenRank-개발트랙" / "mvp_screenshots"
REPO_OUT = ROOT / "docs" / "screenshots"
REPORT = ROOT / "reports" / "screenshots.json"
PORT = 4173

# README에 임베드할 대표 6장 → docs/screenshots/ 로 복사
REPO_SHOTS = {
    "01_home_desktop_1280.png": "home-desktop-1280.png",
    "02_scorecard_desktop_1280.png": "scorecard-desktop-1280.png",
    "03_curtain_desktop_1280.png": "curtain-desktop-1280.png",
    "10_home_mobile_390.png": "home-mobile-390.png",
    "11_scorecard_mobile_390.png": "scorecard-mobile-390.png",
    "12_curtain_mobile_390.png": "curtain-mobile-390.png",
}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(DIST))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="", help="라이브 URL (생략 시 로컬 dist 서버)")
    ap.add_argument("--tag", default="", help="파일 이름 접미사 (예: live)")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(exist_ok=True)
    rep = ROOT / "reports" / "build_report.json"
    today = json.loads(rep.read_text(encoding="utf-8"))["today"] if rep.exists() else "2026-12-29"

    srv = None
    if args.base:
        base = args.base.rstrip("/")
    else:
        srv = serve()
        base = f"http://127.0.0.1:{PORT}"
    shots = []
    suffix = f"_{args.tag}" if args.tag else ""

    def fname(name: str) -> str:
        if not suffix:
            return name
        p = Path(name)
        return f"{p.stem}{suffix}{p.suffix}"

    # 대표 공연·질문·빈 결과 찾기 (로컬 dist 기준)
    first_show = "PF302516"
    first_q = "entertainment-best-general-5"
    empty_path = None
    for cand in (f"/date/{today}/jeju/classic/", f"/date/{today}/sejong/classic/", f"/date/{today}/ulsan/festival/"):
        f = DIST / cand.strip("/") / "index.html"
        if f.exists() and 'content="noindex,follow"' in f.read_text(encoding="utf-8"):
            empty_path = cand
            break
    if empty_path is None:
        empty_path = f"/date/{today}/jeju/classic/"

    def snap(page, name, full=False):
        path = OUT / fname(name)
        page.screenshot(path=str(path), full_page=full)
        shots.append({"file": str(path), "url": page.url, "viewport": page.viewport_size})
        print("shot", path.name)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------- desktop ----------
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)
        snap(page, "01_home_desktop_1280.png")
        href = page.locator(".ticket-link").first.get_attribute("href")
        if href:
            first_show = href.strip("/").split("/")[-1]
        page.locator("#scorecard").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        snap(page, "02_scorecard_desktop_1280.png")
        page.locator("#cumulative").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        snap(page, "02b_cumulative_desktop_1280.png")
        page.locator("#unmatched").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        snap(page, "02c_unmatched_desktop_1280.png")
        page.locator("#findings").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        snap(page, "02d_home_findings_desktop_1280.png")
        page.locator("#questions").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        snap(page, "03_home_questions_desktop_1280.png")

        page.goto(base + f"/q/{first_q}/", wait_until="networkidle")
        page.wait_for_timeout(300)
        snap(page, "04_question_desktop_1280.png")
        page.evaluate("window.scrollTo(0, 700)")
        page.wait_for_timeout(250)
        snap(page, "05_question_ranking_desktop_1280.png")

        page.goto(base + "/scorecard/", wait_until="networkidle")
        page.wait_for_timeout(350)
        snap(page, "05b_scorecard_page_desktop_1280.png")
        page.evaluate("window.scrollTo(0, 900)")
        page.wait_for_timeout(250)
        snap(page, "05c_scorecard_matrix_desktop_1280.png")

        page.goto(base + f"/show/{first_show}/", wait_until="networkidle")
        page.wait_for_timeout(1600)  # 막이 열린 뒤
        snap(page, "06_show_desktop_1280.png")
        page.evaluate("window.scrollTo(0, 760)")
        page.wait_for_timeout(250)
        snap(page, "07_show_ai_reason_desktop_1280.png")

        page.goto(base + f"/date/2027-01-01/all/all/", wait_until="networkidle")
        page.wait_for_timeout(350)
        snap(page, "08_holiday_2027-01-01_desktop_1280.png")

        page.goto(base + "/how/", wait_until="networkidle")
        page.wait_for_timeout(300)
        snap(page, "08_how_desktop_1280.png")
        ctx.close()

        # ---------- desktop: ticket click → curtain overlay ----------
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle")
        page.locator(".ticket").first.click()
        page.wait_for_selector("#curtain.is-armed", timeout=8000)
        page.wait_for_timeout(1500)
        snap(page, "03_curtain_desktop_1280.png")
        page.locator("#curtain-close").click()
        page.wait_for_timeout(1000)
        ctx.close()

        # ---------- mobile 390 ----------
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)
        snap(page, "10_home_mobile_390.png")
        page.locator("#scorecard").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        snap(page, "11_scorecard_mobile_390.png")
        page.locator("#tickets").scroll_into_view_if_needed()
        page.evaluate("window.scrollBy(0, -70)")
        page.wait_for_timeout(250)
        snap(page, "11b_home_tickets_mobile_390.png")
        page.locator("#findings").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        snap(page, "12_home_findings_mobile_390.png")

        page.goto(base + "/scorecard/", wait_until="networkidle")
        page.wait_for_timeout(350)
        snap(page, "13b_scorecard_page_mobile_390.png")

        page.goto(base + f"/show/{first_show}/", wait_until="networkidle")
        page.wait_for_timeout(1600)
        snap(page, "13_show_mobile_390.png")
        page.evaluate("window.scrollTo(0, 720)")
        page.wait_for_timeout(250)
        snap(page, "14_show_ai_reason_mobile_390.png")

        page.goto(base + f"/q/{first_q}/", wait_until="networkidle")
        page.wait_for_timeout(300)
        snap(page, "15_question_mobile_390.png")
        page.evaluate("window.scrollTo(0, 560)")
        page.wait_for_timeout(250)
        snap(page, "16_question_ranking_mobile_390.png")

        page.goto(base + empty_path, wait_until="networkidle")
        page.wait_for_timeout(300)
        snap(page, "17_empty_state_mobile_390.png")

        page.goto(base + "/", wait_until="networkidle")
        page.locator(".ticket").first.click()
        page.wait_for_selector("#curtain.is-armed", timeout=8000)
        page.wait_for_timeout(1500)
        snap(page, "12_curtain_mobile_390.png")
        ctx.close()

        browser.close()

    if srv:
        srv.shutdown()

    # README용 대표 스크린샷 → docs/screenshots/
    if not args.tag:
        REPO_OUT.mkdir(parents=True, exist_ok=True)
        copied = []
        for src_name, dst_name in REPO_SHOTS.items():
            src = OUT / src_name
            if src.exists():
                shutil.copy2(src, REPO_OUT / dst_name)
                copied.append(str(REPO_OUT / dst_name))
    else:
        copied = []

    REPORT.write_text(json.dumps({
        "base": base, "out": str(OUT), "shots": shots, "first_show": first_show,
        "empty_path": empty_path, "repo_shots": copied,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("done", len(shots), "shots →", OUT)


if __name__ == "__main__":
    main()
