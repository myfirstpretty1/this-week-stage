#!/usr/bin/env python3
"""웹 글꼴 서브셋 생성 — dist HTML에 실제로 쓰인 글자만 woff2로 묶는다.

원본 글꼴(OFI/OFL)은 `src/`에 두고, `src/static/fonts/*.woff2`를 이 스크립트로 만든다.
`scripts/build.py`를 한 번 실행해 dist HTML을 만든 뒤 실행하면 된다.

사용: python3 scripts/subset_fonts.py && python3 scripts/build.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from fontTools import subset

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
SRC = ROOT / "src"
OUT = SRC / "static" / "fonts"

FONTS = [
    ("Hahmlet-Variable.ttf", "hahmlet.woff2"),
    ("Pretendard-Regular.otf", "pretendard-regular.woff2"),
    ("Pretendard-SemiBold.otf", "pretendard-semibold.woff2"),
    ("JetBrainsMono-Variable.ttf", "jetbrainsmono.woff2"),
]

BASIC = "".join(chr(i) for i in range(32, 127)) + "…·—–‘’“”「」『』〈〉（）［］×→←↑↓✓▶■□●○※"


def collect_text() -> str:
    chars = set(BASIC)
    if DIST.exists():
        for html in DIST.rglob("*.html"):
            try:
                chars.update(html.read_text(encoding="utf-8"))
            except Exception:
                pass
    # og 이미지/캘린더 등에 쓰는 글자도 포함
    chars.update("무대공연중예정종료출처정보측정주주차번역예매처열기캘린더저장공유링크출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)")
    text = "".join(sorted({c for c in chars if ord(c) >= 32}))
    return text


def make_subset(src: Path, dst: Path, text: str) -> None:
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    opts.recommended_glyphs = True
    opts.hinting = False
    opts.drop_tables += ["FFTM"]
    font = subset.load_font(str(src), opts)
    ss = subset.Subsetter(options=opts)
    ss.populate(text=text)
    ss.subset(font)
    dst.parent.mkdir(parents=True, exist_ok=True)
    subset.save_font(font, str(dst), opts)


def main() -> int:
    text = collect_text()
    print(f"[fonts] characters: {len(text)}")
    for src_name, out_name in FONTS:
        src = SRC / src_name
        dst = OUT / out_name
        if not src.exists():
            print(f"[fonts] missing source: {src}")
            continue
        make_subset(src, dst, text)
        print(f"[fonts] {out_name}: {dst.stat().st_size:,} bytes (from {src_name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
