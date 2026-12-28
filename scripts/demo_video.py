#!/usr/bin/env python3
"""60초 시연 영상 제작 — 라이브 사이트를 Playwright로 실제 조작·녹화 → 자막 오버레이 → MP4(+faststart).

- 입력: --base (기본 https://this-week-stage.vercel.app)
- 출력: downloads/GenRank-개발트랙/이번주무대_v2_시연영상_60초.mp4
        downloads/GenRank-개발트랙/이번주무대_v2_시연영상_60초_콘택트시트.png
- 시나리오: 홈 결론 → AI 헛추천 성적표 → 날짜 변경(1.1 공휴일 HOL → 1.2 토 주말)
           → 티켓 커튼 오버레이 → GenRank 원문 근거 → 예매처 이동 → 아웃트로
- 실행: LD_LIBRARY_PATH=... python3 scripts/demo_video.py
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT.parents[1] / "work-tmp" / "demo-video"
OUT_DIR = ROOT.parents[1] / "downloads" / "GenRank-개발트랙"
VIDEO_NAME = "이번주무대_v2_시연영상_60초.mp4"
SHEET_NAME = "이번주무대_v2_시연영상_60초_콘택트시트.png"
W, H = 1280, 720
FONT_SANS = ROOT / "src" / "Pretendard-SemiBold.otf"
FONT_MONO = ROOT / "src" / "JetBrainsMono-Variable.ttf"
FONT_SERIF = ROOT / "src" / "Hahmlet-Variable.ttf"

PAPER = (244, 241, 232, 248)
INK = (24, 22, 17, 255)
INK2 = (93, 88, 77, 255)
RED = (179, 38, 30, 255)
RULE = (214, 206, 190, 255)


def smooth_scroll(page, y: float, ms: int, selector: str | None = None) -> None:
    """window 또는 지정 스크롤 컨테이너를 부드럽게 이동."""
    page.evaluate(
        """([y, ms, sel]) => new Promise(res => {
            const box = sel ? document.querySelector(sel) : null;
            const start = box ? box.scrollTop : window.scrollY;
            const t0 = performance.now();
            function step(now) {
                const k = Math.min(1, (now - t0) / ms);
                const e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
                const v = start + (y - start) * e;
                if (box) box.scrollTop = v; else window.scrollTo(0, v);
                if (k < 1) requestAnimationFrame(step); else res(true);
            }
            requestAnimationFrame(step);
        })""",
        [y, ms, selector],
    )


def scroll_to_el(page, selector: str, offset: int = 40, ms: int = 650, container: str | None = None) -> None:
    y = page.evaluate(
        """([sel, off, cont]) => {
            const el = document.querySelector(sel);
            if (!el) return null;
            if (cont) {
                const box = document.querySelector(cont);
                return el.getBoundingClientRect().top + box.scrollTop - off;
            }
            return el.getBoundingClientRect().top + window.scrollY - off;
        }""",
        [selector, offset, container],
    )
    if y is not None:
        smooth_scroll(page, max(0.0, y), ms, container)


def record(base: str) -> dict:
    WORK.mkdir(parents=True, exist_ok=True)
    for sub in ("video", "captions", "frames"):
        d = WORK / sub
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    events: list[tuple[str, float]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(
            viewport={"width": W, "height": H},
            device_scale_factor=1,
            locale="ko-KR",
            record_video_dir=str(WORK / "video"),
            record_video_size={"width": W, "height": H},
        )
        page = ctx.new_page()
        t0 = time.time()

        def mark(name: str) -> float:
            t = round(time.time() - t0, 2)
            events.append((name, t))
            print(f"  [{t:5.1f}s] {name}", flush=True)
            return t

        # 0) 홈 (오늘 12-29) — 결론 히어로 + 성적표 시작
        page.goto(base + "/", wait_until="networkidle", timeout=60000)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(1200)
        mark("intro_start")

        # 1) AI 헛추천 성적표
        scroll_to_el(page, "#scorecard", offset=8, ms=1100)
        page.wait_for_timeout(1500)
        mark("scorecard")
        page.wait_for_timeout(4600)
        # 성적표 아래 기능 줄까지 살짝
        smooth_scroll(page, 640, 900)
        page.wait_for_timeout(1700)

        # 2) 날짜 칩 → 1.1 금(공휴일, HOL 회차)
        scroll_to_el(page, ".filters", offset=0, ms=900)
        page.wait_for_timeout(600)
        mark("to_holiday")
        page.click('a.chip[href="/date/2027-01-01/seoul/all/"]')
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        scroll_to_el(page, ".filters", offset=0, ms=1)  # 필터를 위에 고정
        page.wait_for_timeout(2200)
        mark("holiday_1_1")
        # 티켓 첫 장(레베카, 공휴일 HOL 회차)이 보이게 살짝 내림
        smooth_scroll(page, 430, 750)
        page.wait_for_timeout(2100)

        # 3) 날짜 칩 → 1.2 토(주말)
        smooth_scroll(page, 0, 600)
        page.wait_for_timeout(300)
        page.click('a.chip[href="/date/2027-01-02/seoul/all/"]')
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        scroll_to_el(page, ".filters", offset=0, ms=1)
        page.wait_for_timeout(500)
        mark("weekend_1_2")
        smooth_scroll(page, 420, 750)
        page.wait_for_timeout(2300)

        # 4) 티켓 클릭 → 커튼 오버레이 (시카고 [서울] · 예매처 LG아트센터)
        page.click('article.ticket[data-href="/show/PF302015/"]')
        page.wait_for_selector("#curtain.is-armed", timeout=8000)
        page.wait_for_timeout(1300)
        mark("curtain")
        # 공연 정보(공연시간 HOL)가 보이게
        scroll_to_el(page, ".show-head", offset=-10, ms=500, container=".curtain-sheet")
        page.wait_for_timeout(1300)
        smooth_scroll(page, 320, 650, ".curtain-sheet")
        page.wait_for_timeout(2000)

        # 5) 왜 AI가 이 공연을 불렀나 (GenRank 원문 근거)
        mark("ai_panel")
        scroll_to_el(page, ".ai-panel", offset=64, ms=850, container=".curtain-sheet")
        page.wait_for_timeout(3200)
        smooth_scroll(page, page.evaluate("document.querySelector('.curtain-sheet').scrollTop") + 220, 700, ".curtain-sheet")
        page.wait_for_timeout(2300)

        # 6) 예매처 열기 → 실제 예매 페이지
        scroll_to_el(page, ".curtain-sheet", offset=0, ms=600, container=".curtain-sheet")
        page.wait_for_timeout(500)
        mark("booking")
        booking_href = page.locator(".btn-primary").first.get_attribute("href")
        print("  booking href:", booking_href, flush=True)
        try:
            with ctx.expect_page(timeout=5000) as pinfo:
                page.click(".btn-primary")
            pop = pinfo.value
            try:
                pop.wait_for_load_state("domcontentloaded", timeout=15000)
                page.wait_for_timeout(1800)
                pop_url = pop.url
            finally:
                pop.close()
        except Exception:
            pop_url = None
        # 새 탭 대신 같은 녹화 화면에서 실제 예매 URL로 이동
        page.goto(booking_href or pop_url or "about:blank", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3200)
        mark("booking_page")
        page.wait_for_timeout(2600)

        # 7) 아웃트로 — 홈
        page.goto(base + "/", wait_until="networkidle", timeout=60000)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(1500)
        mark("outro")
        page.wait_for_timeout(3400)
        mark("end")

        video_path = page.video.path()
        ctx.close()
        browser.close()

    return {"video": str(video_path), "events": events, "t0": t0}


def probe_duration(path: str | Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def make_caption(idx: int, total: int, text: str, out: Path) -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bar_top = H - 118
    d.rectangle([0, bar_top, W, H], fill=PAPER)
    d.rectangle([0, bar_top - 2, W, bar_top], fill=INK)
    f_small = ImageFont.truetype(str(FONT_SANS), 13)
    f_num = ImageFont.truetype(str(FONT_MONO), 12)
    f_main = ImageFont.truetype(str(FONT_SANS), 27)
    d.rectangle([46, bar_top + 16, 46 + 6, bar_top + 30], fill=RED)
    d.text((62, bar_top + 13), "이번 주 무대 · 60초 시연 · LIVE this-week-stage.vercel.app", font=f_small, fill=INK2)
    d.text((W - 46 - d.textlength(f"{idx:02d} / {total:02d}", font=f_num), bar_top + 14), f"{idx:02d} / {total:02d}", font=f_num, fill=INK2)
    # main text (한 줄 우선, 길면 두 줄)
    max_w = W - 92
    if d.textlength(text, font=f_main) <= max_w:
        d.text((46, bar_top + 48), text, font=f_main, fill=INK)
    else:
        words = text.split(" ")
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if d.textlength(trial, font=f_main) <= max_w:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        for i, ln in enumerate(lines[:2]):
            d.text((46, bar_top + 40 + i * 36), ln, font=f_main, fill=INK)
    img.save(out, "PNG")


def build_video(rec: dict, out_mp4: Path) -> dict:
    video = Path(rec["video"])
    ev = dict(rec["events"])
    dur = probe_duration(video)
    # 영상 길이에 맞춰 아웃트로 종료를 자른다 (60초 이내 — 출력은 58.9초로 고정)
    end_t = min(dur, 58.8)
    phases = [
        ("intro", None, ev["scorecard"], "GenRank.com AI 6곳이 추천한 공연 — 그 날 진짜 무대에 올라 있나?"),
        ("scorecard", ev["scorecard"], ev["to_holiday"], "「AI 헛추천 성적표」 — AI 6곳을 관람 가능·휴연·일정 미확인으로 채점, 합계 88.5점"),
        ("holiday", ev["to_holiday"], ev["weekend_1_2"], "날짜를 바꾸면 목록이 바뀝니다 — 1월 1일 공휴일은 KOPIS HOL(...) 회차 적용"),
        ("weekend", ev["weekend_1_2"], ev["curtain"], "주말(1월 2일 토) — 이번 주 AI가 부른 서울 공연 16편, 회차 시간까지 한눈에"),
        ("curtain", ev["curtain"], ev["ai_panel"], "티켓을 누르면 커튼이 열리며 — 실제 공연 정보·가격·예매처·캘린더 저장(.ics)"),
        ("ai_panel", ev["ai_panel"], ev["booking"], "왜 AI가 이 공연을 불렀나 — GenRank.com 이번 주 AI 답변·원문 발췌·질문 순위"),
        ("booking", ev["booking"], ev["outro"], "예매처 열기 — 실제 공연 예매 페이지(LG아트센터)로 이동"),
        ("outro", ev["outro"], end_t - 0.7, "이번 주 무대 · this-week-stage.vercel.app — AI 추천 × KOPIS 교차검증 (60초 시연)"),
    ]
    caps_dir = WORK / "captions"
    inputs = ["-i", str(video)]
    filters = ["[0:v]scale=1280:720,fps=30,format=yuv420p[v0]"]
    prev = "v0"
    cap_rows = []
    for i, (key, a, b, text) in enumerate(phases, 1):
        start = round(max(0.0, (a if a is not None else 0.4) + (0.0 if a is None else 0.25)), 2)
        end = round(min(end_t, b - 0.25), 2)
        if end - start < 0.5:
            continue
        cap = caps_dir / f"cap_{i:02d}.png"
        make_caption(i, len(phases), text, cap)
        inputs += ["-i", str(cap)]
        filters.append(f"[{prev}][{i}:v]overlay=0:0:enable='between(t,{start},{end})'[v{i}]")
        prev = f"v{i}"
        cap_rows.append({"key": key, "start": start, "end": end, "text": text, "png": str(cap)})
    filters.append(f"[{prev}]fade=t=in:st=0.12:d=0.5,fade=t=out:st={round(max(0.0, end_t - 0.9), 2)}:d=0.8[vout]")
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[vout]",
           "-c:v", "libx264", "-preset", "slow", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
           "-t", "58.9", "-movflags", "+faststart", "-an", str(out_mp4)]
    print("ffmpeg...", flush=True)
    subprocess.run(cmd, check=True, capture_output=True)
    return {"raw": str(video), "raw_duration": round(dur, 2), "out": str(out_mp4), "captions": cap_rows}


def make_contact_sheet(mp4: Path, out_png: Path) -> None:
    frames_dir = WORK / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    dur = probe_duration(mp4)
    n = 12
    times = [round(dur * (i + 0.5) / n, 2) for i in range(n)]
    for i, t in enumerate(times):
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t}", "-i", str(mp4), "-frames:v", "1", "-q:v", "2", str(frames_dir / f"f{i:02d}.png")],
            check=True, capture_output=True,
        )
    cols, rows = 4, 3
    tw, th = 480, 270
    pad, cap_h = 14, 30
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * (th + cap_h) + (rows + 1) * pad), (244, 241, 232))
    d = ImageDraw.Draw(sheet)
    f = ImageFont.truetype(str(FONT_MONO), 14)
    for i, t in enumerate(times):
        fr = Image.open(frames_dir / f"f{i:02d}.png").convert("RGB").resize((tw, th))
        cx = pad + (i % cols) * (tw + pad)
        cy = pad + (i // cols) * (th + cap_h + pad)
        sheet.paste(fr, (cx, cy))
        d.rectangle([cx, cy, cx + tw - 1, cy + th - 1], outline=(24, 22, 17), width=1)
        d.text((cx + 4, cy + th + 7), f"{i + 1:02d} · {t:05.1f}s", font=f, fill=(93, 88, 77))
    sheet.save(out_png, "PNG")
    print("sheet →", out_png)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://this-week-stage.vercel.app")
    ap.add_argument("--out", default=str(OUT_DIR / VIDEO_NAME))
    ap.add_argument("--reuse", action="store_true", help="이전 녹화(raw+events)로 자막·인코딩만 다시")
    args = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = ROOT / "reports" / "demo_video.json"
    if args.reuse and report.exists():
        prev = json.loads(report.read_text(encoding="utf-8"))
        rec = {"video": prev["raw"], "events": [tuple(x) for x in prev["events"]]}
        print("[demo] reuse raw", prev["raw"])
    else:
        print("[demo] recording", args.base)
        rec = record(args.base.rstrip("/"))
    out_mp4 = Path(args.out)
    info = build_video(rec, out_mp4)
    info["events"] = rec["events"]
    info["duration"] = round(probe_duration(out_mp4), 2)
    info["size_mb"] = round(out_mp4.stat().st_size / 1024 / 1024, 2)
    sheet = OUT_DIR / SHEET_NAME
    make_contact_sheet(out_mp4, sheet)
    info["contact_sheet"] = str(sheet)
    report.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in info.items() if k not in ("captions", "events")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
