"""OG 이미지(1200×630 PNG) 생성 — Pillow + 사이트 글꼴."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
PAPER = (244, 241, 232)
INK = (24, 22, 17)
INK2 = (93, 88, 77)
RULE = (214, 206, 190)
RED = (179, 38, 30)

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


class OgRenderer:
    def __init__(self, src_dir: Path, out_dir: Path):
        self.src = src_dir
        self.out = out_dir
        self.out.mkdir(parents=True, exist_ok=True)
        self.files = {
            "serif": src_dir / "Hahmlet-Variable.ttf",
            "sans": src_dir / "Pretendard-Regular.otf",
            "sans_bold": src_dir / "Pretendard-SemiBold.otf",
            "mono": src_dir / "JetBrainsMono-Variable.ttf",
        }

    def _font(self, kind: str, size: int, weight: int | None = None):
        key = (kind, size, weight)
        if key in _FONT_CACHE:
            return _FONT_CACHE[key]
        path = self.files[kind]
        f = ImageFont.truetype(str(path), size)
        if weight:
            try:
                f.set_variation_by_axes([weight])
            except Exception:
                pass
        _FONT_CACHE[key] = f
        return f

    def render(self, *, key: str, kicker: str, title: str, meta: str, stamp: str = "", stamp_red: bool = True, footer: str = "") -> str:
        """이미지를 만들고 `/og/{key}.png` 상대 경로를 반환한다(이미 있으면 재사용)."""
        h = hashlib.sha1(f"{kicker}|{title}|{meta}|{stamp}|{stamp_red}|{footer}".encode()).hexdigest()[:8]
        name = f"{key}-{h}.png"
        path = self.out / name
        rel = f"/og/{name}"
        if path.exists():
            return rel
        img = Image.new("RGB", (W, H), PAPER)
        d = ImageDraw.Draw(img)
        # rules
        d.rectangle([0, 0, W, 14], fill=INK)
        d.line([(60, 560), (W - 60, 560)], fill=INK, width=2)
        d.line([(60, 66), (W - 60, 66)], fill=RULE, width=1)

        # kicker
        d.text((60, 88), kicker[:60], font=self._font("mono", 22), fill=INK2)

        # title (serif, wrap)
        max_w = W - 120 - (190 if stamp else 0)
        size = 66
        title_font = self._font("serif", size, 700)
        lines = self._wrap(d, title, title_font, max_w)
        while len(lines) > 3 and size > 40:
            size -= 6
            title_font = self._font("serif", size, 700)
            lines = self._wrap(d, title, title_font, max_w)
        lines = lines[:3]
        if len(lines) == 3 and len(title) > 30:
            # 마지막 줄 말줄임
            while d.textlength(lines[2] + "…", font=title_font) > max_w and len(lines[2]) > 1:
                lines[2] = lines[2][:-1]
            lines[2] += "…"
        y = 140
        for ln in lines:
            d.text((60, y), ln, font=title_font, fill=INK)
            y += int(size * 1.22)

        # meta (sans)
        meta_font = self._font("sans", 27)
        my = max(y + 22, 360)
        for ln in self._wrap(d, meta, meta_font, W - 120)[:3]:
            d.text((60, my), ln, font=meta_font, fill=INK2)
            my += 40

        # stamp
        if stamp:
            sfont = self._font("mono", 30, 600)
            tw = d.textlength(stamp, font=sfont)
            bx0, by0 = W - 60 - tw - 44, 92
            col = RED if stamp_red else INK
            d.rectangle([bx0, by0, bx0 + tw + 44, by0 + 66], outline=col, width=3)
            d.rectangle([bx0 + 5, by0 + 5, bx0 + tw + 39, by0 + 61], outline=col, width=1)
            d.text((bx0 + 22, by0 + 14), stamp, font=sfont, fill=col)

        # footer
        ffont = self._font("mono", 19)
        d.text((60, 582), footer or "출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)", font=ffont, fill=INK2)
        img.save(path, "PNG", optimize=True)
        return rel

    @staticmethod
    def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
        text = re.sub(r"\s+", " ", text or "").strip()
        words = text.split(" ") if " " in text else list(text)
        sep = " " if " " in text else ""
        lines: list[str] = []
        cur = ""
        for w in words:
            trial = (cur + sep + w).strip() if cur else w
            if draw.textlength(trial, font=font) <= max_w or not cur:
                cur = trial
            else:
                # 한글은 글자 단위로도 쪼갠다
                if draw.textlength(w, font=font) > max_w:
                    part = ""
                    for ch in w:
                        if draw.textlength(part + ch, font=font) > max_w and part:
                            lines.append(part)
                            part = ch
                        else:
                            part += ch
                    cur = part
                else:
                    lines.append(cur)
                    cur = w
        if cur:
            lines.append(cur)
        return lines
