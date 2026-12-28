#!/usr/bin/env python3
"""빌드 결과를 로컬 HTTP 서버로 잠깐 띄워 Playwright로 스크린샷을 찍는다.

- 데스크톱(1280) · 모바일(390) · 티켓 상세(커튼 열린 상태) · 오버레이 커튼 · 빈 결과 화면
- 저장 위치: downloads/GenRank-개발트랙/mvp_screenshots/
- 서버는 스크립트가 끝나면 함께 종료된다.

실행: python3 scripts/screenshot.py   (LD_LIBRARY_PATH 등은 실행 환경에서 Chromium용으로 설정)
"""
from __future__ import annotations

import functools
import http.server
import json
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OUT = ROOT.parents[1] / "downloads" / "GenRank-개발트랙" / "mvp_screenshots"
REPORT = ROOT / "reports" / "screenshots.json"
PORT = 4173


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
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(exist_ok=True)
    srv = serve()
    base = f"http://127.0.0.1:{PORT}"
    shots = []

    # 대표 공연·질문·빈 결과 찾기
    first_show = "PF302516"
    first_q = "entertainment-best-general-5"
    empty_path = None
    for cand in ("/date/2026-12-28/jeju/classic/", "/date/2026-12-28/sejong/classic/", "/date/2026-12-28/ulsan/festival/"):
        if (DIST / cand.strip("/") / "index.html").exists():
            txt = (DIST / cand.strip("/") / "index.html").read_text(encoding="utf-8")
            if "AI가 부른 공연이 없습니다" in txt:
                empty_path = cand
                break

    def snap(page, name, full=False):
        path = OUT / name
        page.screenshot(path=str(path), full_page=full)
        shots.append({"file": str(path), "url": page.url, "viewport": page.viewport_size})
        print("shot", name)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------- desktop ----------
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(400)
        snap(page, "01_home_desktop_1280.png")
        href = page.locator(".ticket-link").first.get_attribute("href")
        if href:
            first_show = href.strip("/").split("/")[-1]
        page.locator("#findings").scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        snap(page, "02_home_findings_desktop_1280.png")
        page.locator("#questions").scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        snap(page, "03_home_questions_desktop_1280.png")

        page.goto(base + f"/q/{first_q}/", wait_until="networkidle")
        page.wait_for_timeout(300)
        snap(page, "04_question_desktop_1280.png")
        page.evaluate("window.scrollTo(0, 700)")
        page.wait_for_timeout(200)
        snap(page, "05_question_ranking_desktop_1280.png")

        page.goto(base + f"/show/{first_show}/", wait_until="networkidle")
        page.wait_for_timeout(1600)  # 막이 열린 뒤
        snap(page, "06_show_desktop_1280.png")
        page.evaluate("window.scrollTo(0, 760)")
        page.wait_for_timeout(200)
        snap(page, "07_show_ai_reason_desktop_1280.png")

        page.goto(base + "/how/", wait_until="networkidle")
        page.wait_for_timeout(300)
        snap(page, "08_how_desktop_1280.png")
        ctx.close()

        # ---------- desktop: ticket click → curtain overlay ----------
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle")
        page.locator(".ticket").first.click()
        page.wait_for_selector("#curtain.is-armed", timeout=6000)
        page.wait_for_timeout(1400)
        snap(page, "09_curtain_open_desktop_1280.png")
        ctx.close()

        # ---------- mobile 390 ----------
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(400)
        snap(page, "10_home_mobile_390.png")
        page.locator(".tickets").scroll_into_view_if_needed()
        page.evaluate("window.scrollBy(0, -70)")
        page.wait_for_timeout(200)
        snap(page, "11_home_tickets_mobile_390.png")
        page.locator("#findings").scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        snap(page, "12_home_findings_mobile_390.png")

        page.goto(base + f"/show/{first_show}/", wait_until="networkidle")
        page.wait_for_timeout(1600)
        snap(page, "13_show_mobile_390.png")
        page.evaluate("window.scrollTo(0, 720)")
        page.wait_for_timeout(200)
        snap(page, "14_show_ai_reason_mobile_390.png")

        page.goto(base + f"/q/{first_q}/", wait_until="networkidle")
        page.wait_for_timeout(300)
        snap(page, "15_question_mobile_390.png")
        page.evaluate("window.scrollTo(0, 560)")
        page.wait_for_timeout(200)
        snap(page, "16_question_ranking_mobile_390.png")

        if empty_path:
            page.goto(base + empty_path, wait_until="networkidle")
            page.wait_for_timeout(300)
            snap(page, "17_empty_state_mobile_390.png")

        page.goto(base + "/", wait_until="networkidle")
        page.locator(".ticket").first.click()
        page.wait_for_selector("#curtain.is-armed", timeout=6000)
        page.wait_for_timeout(1400)
        snap(page, "18_curtain_open_mobile_390.png")
        ctx.close()

        browser.close()

    srv.shutdown()
    REPORT.write_text(json.dumps({"out": str(OUT), "shots": shots, "first_show": first_show, "empty_path": empty_path}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("done", len(shots), "shots →", OUT)


if __name__ == "__main__":
    main()
