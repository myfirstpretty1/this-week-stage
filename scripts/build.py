#!/usr/bin/env python3
"""이번 주 무대 — 정적 사이트 생성기 (SSG).

`data/` 스냅샷(GenRank.com · KOPIS)을 읽어 `dist/`에 모든 페이지의 완성 HTML을 만든다.
- 모든 수치는 빌드 때마다 스냅샷에서 다시 계산(src/lib/findings.py).
- 페이지마다 <title>, <meta description>, canonical, og:image(PNG), JSON-LD를 넣는다.
- robots.txt · sitemap.xml · 404.html · .ics · favicon을 함께 만든다.
- API 키는 여기서 쓰지 않는다(수집 스크립트에서만 환경변수로 읽음).

실행: python3 scripts/build.py
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from jinja2 import Environment, FileSystemLoader, select_autoescape  # noqa: E402

from lib.data import Snapshot, fmt_date_ko, fmt_date_short, parse_date, WEEKDAY_KO  # noqa: E402
from lib.findings import compute_findings, question_findings  # noqa: E402
from lib.ics import build_ics  # noqa: E402
from lib.og import OgRenderer  # noqa: E402

SRC = ROOT / "src"
TEMPLATES = SRC / "templates"
STATIC = SRC / "static"
DIST = ROOT / "dist"


def date_label(d: str) -> str:
    return fmt_date_ko(d, True)


def dshort(d: str) -> str:
    dt = parse_date(d)
    return f"{dt.month}.{dt.day}"


def weekday(d: str) -> str:
    return WEEKDAY_KO[parse_date(d).weekday()]


def main() -> None:
    s = Snapshot(ROOT)
    f = compute_findings(s)

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    macros = env.get_template("_macros.html").module
    env.globals.update({
        "icon": macros.icon,
        "state_stamp": macros.state_stamp,
        "sparkline": macros.sparkline,
        "model_marks": macros.model_marks,
        "ticket": macros.ticket,
        "plain_row": macros.plain_row,
        "ext": macros.ext,
    })

    og = OgRenderer(SRC, DIST / "og")
    sitemap: list[dict] = []

    def abs_url(path: str) -> str:
        return s.base_url + path

    def write(route: str, html: str) -> None:
        if route.endswith("/"):
            out = DIST / route.strip("/") / "index.html" if route != "/" else DIST / "index.html"
        else:
            out = DIST / route.lstrip("/")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")

    def render(
        template: str,
        route: str,
        *,
        context: dict,
        title: str,
        description: str,
        og_key: str,
        og_kicker: str,
        og_title: str,
        og_meta: str,
        og_stamp: str = "",
        og_stamp_red: bool = True,
        og_footer: str = "",
        nav: str = "",
        body_class: str = "",
        show_curtain: bool = False,
        jsonld: dict | None = None,
        og_type: str = "website",
        priority: float = 0.5,
        changefreq: str = "daily",
        sitemap_add: bool = True,
    ) -> None:
        og_rel = og.render(
            key=og_key, kicker=og_kicker, title=og_title, meta=og_meta,
            stamp=og_stamp, stamp_red=og_stamp_red, footer=og_footer,
        )
        page = {
            "title": title,
            "description": description,
            "canonical": abs_url(route),
            "og_image": abs_url(og_rel),
            "og_title": og_title,
            "og_type": og_type,
            "jsonld": jsonld,
        }
        ctx = {
            "s": s, "page": page, "nav_current": nav, "body_class": body_class,
            "show_curtain": show_curtain, "today_label": date_label(s.today),
        }
        ctx.update(context)
        html = env.get_template(template).render(**ctx)
        write(route, html)
        if sitemap_add:
            sitemap.append({"loc": abs_url(route), "priority": priority, "changefreq": changefreq})

    # ------------------------------------------------------------------ static
    (DIST / "static").mkdir(parents=True, exist_ok=True)
    for item in STATIC.iterdir():
        if item.is_dir():
            shutil.copytree(item, DIST / "static" / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, DIST / "static" / item.name)
    # favicon (직접 그린 커튼 표식)
    (DIST / "static" / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="64" height="64">'
        '<rect width="24" height="24" fill="#F4F1E8"/>'
        '<path d="M3 4h18M4 4v16c1.8-1.2 2.6-3 2.8-5.2.2-3.2-1-6.8-1-10.8M20 4v16c-1.8-1.2-2.6-3-2.8-5.2-.2-3.2 1-6.8 1-10.8M12 4v3M9.5 4c0 2 .8 3.2.8 5.2 0 1.8-.8 3-.8 4.8M14.5 4c0 2-.8 3.2-.8 5.2 0 1.8.8 3 .8 4.8" '
        'fill="none" stroke="#181611" stroke-width="1.4" stroke-linecap="round"/></svg>',
        encoding="utf-8",
    )

    # ------------------------------------------------------------------ helpers for filters
    region_options = [{"slug": "all", "name": "전국"}] + s.regions
    genre_options = s.genres  # all + 6

    def filter_obj(day: str, region: str, genre: str, *, is_home: bool = False) -> dict:
        return {
            "date": day,
            "region": region,
            "genre": genre,
            "date_label": date_label(day),
            "month_day": dshort(day),
            "weekday": weekday(day),
            "region_label": s.region_map.get(region, {}).get("name", region),
            "genre_label": s.genre_map.get(genre, {}).get("name", genre),
            "is_home": is_home,
            "path": "/" if is_home else f"/date/{day}/{region}/{genre}/",
        }

    def partition(day: str, region: str, genre: str):
        perfs = s.sort_perfs(s.filter_perfs(day, region, genre))
        ai = [p for p in perfs if p["is_ai"]]
        other = [p for p in perfs if not p["is_ai"]]
        return perfs, ai, other

    def weekend_cards(day: str, region: str, genre: str) -> list[dict]:
        cards = []
        for d in s.date_window:
            dt = parse_date(d)
            if dt.weekday() < 5:
                continue
            perfs = s.filter_perfs(d, region, genre)
            ai = [p for p in perfs if p["is_ai"]]
            cards.append({
                "date": d, "date_label": date_label(d), "ai_count": len(ai), "total": len(perfs),
                "is_weekend": True, "region_label": s.region_map.get(region, {}).get("name", region),
            })
        return cards

    # ------------------------------------------------------------------ home
    def build_index_page(day: str, region: str, genre: str, *, is_home: bool) -> None:
        route = "/" if is_home else f"/date/{day}/{region}/{genre}/"
        perfs, ai, other = partition(day, region, genre)
        nearest = [
            {"date": n["date"], "date_label": date_label(n["date"]), "count": n["count"]}
            for n in s.nearest_dates(day, region, genre)
        ]
        all_window = [f"{date_label(d['date'])} {d['count']}편" for d in s.dates_with_counts(region, genre, ai_only=True) if d["count"]]
        flt = filter_obj(day, region, genre, is_home=is_home)
        context = {
            "filter": flt,
            "ai_perfs": ai,
            "other_perfs": other,
            "other_shown": 8 if is_home else 12,
            "all_count": len(perfs),
            "nearest": nearest,
            "ai_perfs_all_window": all_window,
            "f": f,
            "date_tabs": s.date_tabs(),
            "weekend_cards": weekend_cards(day, region, genre) if is_home else [],
        }
        if is_home:
            title = f"이번 주 무대 — AI가 추천한 공연, 이번 주말 진짜 무대에 올라 있나? ({s.week}주)"
            desc = (
                f"GenRank.com {s.week}주({s.measured_at} 측정) AI {len(s.models)}곳이 이름을 올린 공연·축제 "
                f"{f['unique_entities']}편 중 오늘 서울에서 공연 중인 곳은 {f['ai_onstage_today_seoul']}편. "
                f"날짜·지역·장르를 고르면 지금 실제 무대에 올라 있는 공연만 남습니다. "
                f"출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)."
            )
            og_key = "home"
            og_kicker = f"이번 주 무대 · {s.week}주 · {s.measured_at} 측정"
            og_title = "AI가 추천한 공연, 이번 주말 진짜 무대에 올라 있나."
            og_meta = f"GenRank.com AI {len(s.models)}곳이 부른 {f['unique_entities']}편 중 오늘 서울에서 공연 중 {f['ai_onstage_today_seoul']}편 · 출처: GenRank.com"
            jsonld = {
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": "이번 주 무대",
                "alternateName": "This Week Stage",
                "url": abs_url("/"),
                "description": desc,
                "inLanguage": "ko-KR",
                "publisher": {"@type": "Organization", "name": "이번 주 무대"},
            }
            nav = "today"
            priority = 1.0
        else:
            title = f"{date_label(day)} {flt['region_label']} {flt['genre_label']} — 이번 주 무대 ({s.week}주)"
            desc = (
                f"{date_label(day)} {flt['region_label']}{' ' + flt['genre_label'] if genre != 'all' else ''}에서 AI가 이름을 올리고 실제로 공연 중인 곳은 "
                f"{len(ai)}편. GenRank.com {s.week}주({s.measured_at} 측정) 기준 · 공연 정보: 공연예술통합전산망(KOPIS)."
            )
            og_key = f"date-{day}"
            og_kicker = f"이번 주 무대 · {s.week}주 · {s.measured_at} 측정"
            og_title = f"{date_label(day)} · 이번 주 무대"
            og_meta = f"{s.week}주 ({s.measured_at} 측정) · GenRank.com AI {len(s.models)}곳이 부른 이름 × KOPIS 공연 일정"
            jsonld = {
                "@context": "https://schema.org",
                "@type": "CollectionPage",
                "name": f"{date_label(day)} {flt['region_label']} {flt['genre_label']} — 이번 주 무대",
                "url": abs_url(route),
                "isPartOf": {"@type": "WebSite", "name": "이번 주 무대", "url": abs_url("/")},
            }
            nav = "today"
            priority = 0.8 if (day == s.today and region == "seoul" and genre == "all") else 0.4
        render(
            "index.html", route, context=context, title=title, description=desc,
            og_key=og_key, og_kicker=og_kicker, og_title=og_title, og_meta=og_meta,
            og_stamp="공연중" if ai else "이번 주",
            og_stamp_red=bool(ai),
            nav=nav, show_curtain=bool(ai), jsonld=jsonld, priority=priority,
        )

    build_index_page(s.today, "seoul", "all", is_home=True)
    for d in s.date_window:
        for r in region_options:
            for g in genre_options:
                build_index_page(d, r["slug"], g["slug"], is_home=False)
    print(f"[build] index/date pages done ({len(sitemap)})")

    # ------------------------------------------------------------------ show pages + ics
    ics_count = 0

    def ics_for(perf: dict, day: str) -> str:
        nonlocal ics_count
        rel = f"ics/{perf['id']}-{day}.ics"
        out = DIST / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        venue = s.venues.get(perf["venue_id"], {})
        out.write_text(build_ics(perf, day, venue, s.base_url), encoding="utf-8")
        ics_count += 1
        return "/" + rel

    for perf in s.perfs:
        dates_on = [d for d in s.date_window if s.runs_on(perf, d)]
        default_day = s.today if s.runs_on(perf, s.today) else (
            dates_on[0] if dates_on else (perf["start"] if perf["start"] >= s.today else s.today)
        )
        ics_for(perf, default_day) if not dates_on else None
        for d in dates_on:
            ics_for(perf, d)
        ics_default = f"/ics/{perf['id']}-{default_day}.ics" if (DIST / "ics" / f"{perf['id']}-{default_day}.ics").exists() else f"/ics/{perf['id']}.ics"
        if not dates_on:
            # .ics/{id}.ics 로 저장 (기본 날짜)
            rel = f"ics/{perf['id']}.ics"  # ics_for는 -day 형식을 만든다
            venue = s.venues.get(perf["venue_id"], {})
            (DIST / rel).write_text(build_ics(perf, default_day, venue, s.base_url), encoding="utf-8")
            ics_default = "/" + rel

        venue = s.venues.get(perf["venue_id"], {"id": perf["venue_id"], "name": perf["venue_name"], "region": perf["region"], "district": "", "address": "", "seats": "", "suyu": "", "parking": ""})
        entity_blocks = []
        for pe in perf["entities"]:
            ent = s.entities.get(pe["slug"])
            if ent:
                entity_blocks.append({"ent": ent, "links": ent["links"], "match_type": pe["match_type"]})
        relates = perf.get("relates") or []
        primary_booking = next((r for r in relates if r.get("url")), None)
        kopis_search_url = next((r["url"] for r in relates if "kopis" in (r.get("url") or "").lower() or "KOPIS" in (r.get("name") or "")), None)
        show_dates = []
        for d in s.date_window:
            on = s.runs_on(perf, d)
            show_dates.append({
                "date": d,
                "month_day": dshort(d),
                "weekday": weekday(d),
                "on": on,
                "state_short": {"공연중": "공연중", "공연 예정": "예정", "종료": "종료", "휴연": "휴연"}[s.day_state_label(perf, d)],
            })
        same_venue = [p for p in s.perfs if p["venue_id"] == perf["venue_id"] and p["id"] != perf["id"]]
        same_venue.sort(key=lambda p: ({"02": 0, "00": 1, "01": 2, "03": 3}[p["state_today"]], p["start"]))
        same_venue = same_venue[:6]

        state_label = s.day_state_label(perf, s.today)
        ent_line = ""
        if entity_blocks:
            l0 = entity_blocks[0]["links"][0]
            ent_line = f"AI {len(s.models)}곳 중 {l0['ai_mentioned']}곳이 이번 주 답변에 이름을 올림 · 최근 4주 {l0['of']}편 중 {l0['mentions']}편"
            title = f"{perf['name']} — {perf['venue_name']} ({state_label}) | 이번 주 무대"
            desc = (
                f"{perf['name']} · {perf['venue_name']} · {perf['start']}~{perf['end']} · {perf['age'] or '관람연령 확인'} · "
                f"{s.price_label(perf)}. {ent_line} ({s.week}주 {s.measured_at} 측정). "
                f"출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)."
            )
        else:
            title = f"{perf['name']} — {perf['venue_name']} ({state_label}) | 이번 주 무대"
            desc = (
                f"{perf['name']} · {perf['venue_name']} · {perf['start']}~{perf['end']} · {s.price_label(perf)}. "
                f"이번 주 GenRank.com 질문 top10에는 없는 KOPIS 등록 공연입니다. 공연 정보: 공연예술통합전산망(KOPIS)."
            )
        show_og_title = perf["name"]
        show_og_kicker = f"이번 주 무대 · {perf['genre_name']} · {perf['region_name']}"
        show_og_meta = (f"{perf['venue_name']} · {perf['start']}~{perf['end']} · {state_label} · " + ent_line) if ent_line else f"{perf['venue_name']} · {perf['start']}~{perf['end']} · {state_label}"
        show_og_rel = og.render(
            key=f"show-{perf['id']}", kicker=show_og_kicker, title=show_og_title, meta=show_og_meta,
            stamp=state_label, stamp_red=(perf["state_today"] == "02"),
            footer="출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)",
        )
        jsonld = {
            "@context": "https://schema.org",
            "@type": "Event",
            "name": perf["name"],
            "startDate": perf["start"],
            "endDate": perf["end"],
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": {
                "@type": "Place",
                "name": venue.get("name") or perf["venue_name"],
                "address": {
                    "@type": "PostalAddress",
                    "streetAddress": venue.get("address", ""),
                    "addressLocality": perf["region_name"],
                    "addressCountry": "KR",
                },
            },
            "description": (perf.get("story") or "")[:300],
            "url": abs_url(perf["url"]),
            "image": abs_url(show_og_rel),
        }
        if perf.get("price_from") is not None and primary_booking:
            jsonld["offers"] = {
                "@type": "Offer",
                "price": perf["price_from"],
                "priceCurrency": "KRW",
                "url": primary_booking["url"],
                "availability": "https://schema.org/InStock",
                "validFrom": perf["start"],
            }
        context = {
            "perf": perf, "venue": venue, "entity_blocks": entity_blocks,
            "primary_booking": primary_booking, "kopis_search_url": kopis_search_url,
            "ics_default": ics_default, "show_dates": show_dates, "same_venue": same_venue,
            "canonical_show_url": abs_url(perf["url"]),
        }
        render(
            "show.html", perf["url"], context=context, title=title, description=desc,
            og_key=f"show-{perf['id']}",
            og_kicker=show_og_kicker,
            og_title=show_og_title,
            og_meta=show_og_meta,
            og_stamp=state_label, og_stamp_red=(perf["state_today"] == "02"),
            og_footer="출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)",
            og_type="article", priority=0.8 if perf["is_ai"] else 0.4, sitemap_add=True,
            body_class="page-show",
        )

    # ------------------------------------------------------------------ venues
    venues_by_id: dict[str, list[dict]] = {}
    for p in s.perfs:
        venues_by_id.setdefault(p["venue_id"], []).append(p)
    for vid, perfs_here in venues_by_id.items():
        venue = s.venues.get(vid, {"id": vid, "name": perfs_here[0]["venue_name"], "region": perfs_here[0]["region"], "address": "", "seats": "", "suyu": "", "parking": ""})
        perfs_here = sorted(perfs_here, key=lambda p: ({"02": 0, "00": 1, "01": 2, "03": 3}[p["state_today"]], p["start"], p["name"]))
        rows = []
        for p in perfs_here:
            rows.append({"perf": p, "ai_names": [s.entities[e["slug"]]["name"] for e in p["entities"] if e["slug"] in s.entities]})
        ai_count = sum(1 for p in perfs_here if p["is_ai"])
        today_count = sum(1 for p in perfs_here if s.runs_on(p, s.today))
        region_name = s.region_map.get(venue.get("region", "etc"), {}).get("name", "기타")
        desc = (
            f"{venue['name']} ({region_name}) 이번 주 공연 {len(perfs_here)}편 · AI가 이름을 올린 공연 {ai_count}편. "
            f"{venue.get('address', '')} 공연 정보: 공연예술통합전산망(KOPIS)."
        ).strip()
        render(
            "venue.html", f"/venue/{vid}/",
            context={"venue": venue, "venue_region_name": region_name, "rows": rows, "ai_count": ai_count, "today_count": today_count, "perfs": perfs_here},
            title=f"{venue['name']} — 이번 주 공연 ({region_name}) | 이번 주 무대",
            description=desc,
            og_key=f"venue-{vid}", og_kicker=f"공연장 · {region_name}", og_title=venue["name"],
            og_meta=f"이번 주 공연 {len(perfs_here)}편 · AI 추천 {ai_count}편 · {venue.get('address', '')}",
            og_footer="공연 정보: 공연예술통합전산망(KOPIS)", priority=0.4,
            show_curtain=False,
        )
    print(f"[build] show + venue pages done ({len(sitemap)})")

    # ------------------------------------------------------------------ questions
    genre_q = {
        "musical": ["entertainment-best-general-5"],
        "play": ["entertainment-best-general-7"],
        "family": ["entertainment-best-general-9"],
        "festival": ["entertainment-best-general-4", "cultural-best-general-5", "cultural-best-general"],
        "concert": ["entertainment-best-general-4"],
    }
    cat_name = {c["key"]: c["name_ko"] for c in s.categories}
    for q in s.questions:
        qf = question_findings(s, q)
        cname = cat_name.get(q["category_key"], q["category_key"])
        desc = (
            f"GenRank.com {s.week}주({s.measured_at} 측정) ‘{q['text']}’ AI {q['models_ok']}곳 답변. "
            f"질문 순위 상위 10편 중 오늘 공연 중 {qf['onstage_today']}편, 예정 {qf['states']['예정']}편, 종료 {qf['states']['종료']}편, KOPIS 미등록 {qf['states']['미등록']}편. "
            f"출처: GenRank.com."
        )
        jsonld = {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": q["text"],
            "url": abs_url(q["url"]),
            "numberOfItems": len(q["top"]),
            "itemListElement": [
                {"@type": "ListItem", "position": e["rank"], "name": e["name"], "url": e["genrank_url"]}
                for e in q["top"]
            ],
        }
        render(
            "question.html", q["url"], context={"q": q, "qf": qf, "category_name": cname, "today_label": date_label(s.today)},
            title=f"{q['text']} — AI {q['models_ok']}곳 추천 vs 오늘 무대 | 이번 주 무대",
            description=desc,
            og_key=f"question-{q['slug']}", og_kicker=f"GenRank.com 질문 · {cname} · {s.week}주",
            og_title=q["text"],
            og_meta=f"AI {q['models_ok']}곳 · 최근 4주 {q['top'][0]['of']}편 · 오늘 공연 중 {qf['onstage_today']}편 / 상위 10편 · 출처: GenRank.com",
            og_stamp="질문", og_stamp_red=False,
            og_footer="출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)",
            nav="questions", priority=0.9, jsonld=jsonld,
        )

    # ------------------------------------------------------------------ categories
    surface_label = {m["model_id"]: m["name"] for m in s.models}
    for cat in s.categories:
        cat_questions = [q for q in s.questions if q["category_key"] == cat["key"]]
        desc = (
            f"GenRank.com {cat['name_ko']} 카테고리 {s.week}주({s.measured_at} 측정) 순위 상위 10개와 AI별 언급 횟수. "
            f"질문 {cat['questions_count']}개 · 출처: GenRank.com."
        )
        jsonld = {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": f"GenRank.com {cat['name_ko']} {s.week}주 순위",
            "url": abs_url(f"/category/{cat['key']}/"),
            "itemListElement": [
                {"@type": "ListItem", "position": r["rank"], "name": r["name"],
                 "url": f"https://www.genrank.com/ko-kr/e/{r['slug']}"}
                for r in cat["rankings"]
            ],
        }
        render(
            "category.html", f"/category/{cat['key']}/",
            context={"cat": cat, "cat_questions": cat_questions, "surface_label": surface_label},
            title=f"{cat['name_ko']} 순위 — GenRank.com {s.week}주 | 이번 주 무대",
            description=desc,
            og_key=f"category-{cat['key']}", og_kicker=f"GenRank.com 카테고리 · {s.week}주",
            og_title=f"{cat['name_ko']} 상위 10",
            og_meta=f"1위 {cat['rankings'][0]['name']} {cat['rankings'][0]['score']:.1f} · GENRANK.COM · 출처: GenRank.com",
            og_stamp="순위", og_stamp_red=False, og_footer="출처: GenRank.com",
            priority=0.7, jsonld=jsonld,
        )

    # ------------------------------------------------------------------ genres
    for g in s.genres:
        if g["slug"] == "all":
            continue
        slug = g["slug"]
        perfs_today, ai_today, other_today = partition(s.today, "all", slug)
        dcounts = []
        for d in s.date_window:
            ps = s.filter_perfs(d, "all", slug)
            n = sum(1 for p in ps if p["is_ai"])
            dcounts.append({"date": d, "month_day": dshort(d), "weekday": weekday(d), "count": n})
        qslugs = genre_q.get(slug, [])
        qs = [s.question_map[x] for x in qslugs if x in s.question_map]
        desc = (
            f"{g['name']} 장르 — 오늘({{}}) 전국에서 AI가 이름을 올린 공연 {len(ai_today)}편, KOPIS 등록 {len(perfs_today)}편. "
            f"GenRank.com {s.week}주 기준 · 공연 정보: KOPIS."
        ).format(date_label(s.today))
        render(
            "genre.html", f"/genre/{slug}/",
            context={
                "genre": g, "ai_perfs": ai_today, "other_perfs": other_today,
                "other_shown": 12, "date_counts": dcounts, "questions": qs,
            },
            title=f"{g['name']} — 이번 주 무대에 올라 있는 {g['name']} | 이번 주 무대",
            description=desc,
            og_key=f"genre-{slug}", og_kicker=f"장르 · {g['name']} · {s.week}주",
            og_title=f"이번 주 {g['name']} 무대",
            og_meta=f"오늘 전국 AI 추천 공연 {len(ai_today)}편 / KOPIS 등록 {len(perfs_today)}편 · 출처: GenRank.com",
            og_stamp="공연중" if ai_today else "이번 주", og_stamp_red=bool(ai_today),
            show_curtain=bool(ai_today), priority=0.7,
        )

    # ------------------------------------------------------------------ regions
    for r in s.regions:
        slug = r["slug"]
        perfs_today, ai_today, other_today = partition(s.today, slug, "all")
        dcounts = []
        for d in s.date_window:
            ps = s.filter_perfs(d, slug, "all")
            n = sum(1 for p in ps if p["is_ai"])
            dcounts.append({"date": d, "month_day": dshort(d), "weekday": weekday(d), "count": n})
        gcounts = []
        for g in s.genres:
            if g["slug"] == "all":
                continue
            ps = s.filter_perfs(s.today, slug, g["slug"])
            gcounts.append({"slug": g["slug"], "name": g["name"], "count": sum(1 for p in ps if p["is_ai"])})
        vmap: dict[str, dict] = {}
        for p in s.perfs:
            if p["region"] != slug:
                continue
            if not (p["start"] <= s.date_window[-1] and p["end"] >= s.date_window[0]):
                continue
            v = vmap.setdefault(p["venue_id"], {"id": p["venue_id"], "name": p["venue_name"], "address": (s.venues.get(p["venue_id"]) or {}).get("address", ""), "count": 0, "count_ai": 0})
            v["count"] += 1
            v["count_ai"] += 1 if p["is_ai"] else 0
        vlist = sorted(vmap.values(), key=lambda x: (-x["count_ai"], -x["count"], x["name"]))[:12]
        desc = (
            f"{r['name']} — 오늘 AI가 이름을 올린 공연 {len(ai_today)}편, KOPIS 등록 {len(perfs_today)}편. "
            f"GenRank.com {s.week}주 기준 · 공연 정보: KOPIS."
        )
        render(
            "region.html", f"/region/{slug}/",
            context={
                "region": r, "ai_perfs": ai_today, "other_perfs": other_today, "other_shown": 12,
                "date_counts": dcounts, "genre_counts": gcounts, "venues": vlist,
            },
            title=f"{r['name']} 이번 주 공연 — AI가 부른 공연과 오늘 무대 | 이번 주 무대",
            description=desc,
            og_key=f"region-{slug}", og_kicker=f"지역 · {r['name']} · {s.week}주",
            og_title=f"{r['name']} 이번 주 무대",
            og_meta=f"오늘 AI 추천 {len(ai_today)}편 / KOPIS 등록 {len(perfs_today)}편 · 출처: GenRank.com",
            og_stamp="공연중" if ai_today else "이번 주", og_stamp_red=bool(ai_today),
            show_curtain=bool(ai_today), priority=0.6,
        )

    # ------------------------------------------------------------------ how page
    def read_quota() -> str:
        log = ROOT / "reports" / "fetch_log.jsonl"
        if not log.exists():
            return "수집 기록 없음"
        entries = []
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except Exception:
                pass
        gen = [e for e in entries if e.get("source") == "genrank" and e.get("quota_remaining") is not None]
        if gen:
            last = gen[-1]
            return f"최근 GenRank.com 응답 헤더 기준 — 오늘 남은 호출 {last.get('quota_remaining')} / 이번 달 남은 호출 {last.get('month_remaining')} (기록: reports/fetch_log.jsonl)"
        return "수집 로그 없음"

    kstats = s.kopis.get("stats", {})
    gen_fetched = s.genrank.get("fetched_at", "—")
    kop_fetched = s.kopis.get("snapshot_at", "—")
    status = {
        "genrank_label": "GenRank.com API v2 실측" if not s.genrank_demo else "GenRank.com 공개 스냅샷 (데모)",
        "genrank_detail": f"mode={s.genrank.get('mode')} · source={s.genrank.get('source', 'public_snapshot')} · fetched_at {gen_fetched} · 질문 {len(s.questions)}개 · 모델 {len(s.models)}곳",
        "kopis_label": "KOPIS OpenAPI 실측" if not s.kopis_demo else "KOPIS 연동 대기 (데모 일정)",
        "kopis_detail": f"mode={s.kopis.get('mode')} · source={s.kopis.get('source', 'demo_fixture')} · snapshot_at {kop_fetched} · 공연 {len(s.perfs)}편 · 공연장 {len(s.venues)}곳" if not s.kopis_demo else f"mode={s.kopis.get('mode')} · snapshot_at {kop_fetched} · 공연 {len(s.perfs)}편 (데모)",
        "kopis_scope": (
            f"목록 {kstats.get('list_total', len(s.perfs))}건 중 상세 {kstats.get('details', '—')}건 · 목록만 {kstats.get('list_only', '—')}건 · "
            f"오늘-7일 ~ 오늘+45일 · 사이트 주간 {kstats.get('window', [s.date_window[0], s.date_window[-1]])[0]}~{kstats.get('window', ['', s.date_window[-1]])[1]}"
            if not s.kopis_demo else f"데모 일정 {len(s.perfs)}편 · 사이트 주간 {s.date_window[0]}~{s.date_window[-1]}"
        ),
        "quota_detail": read_quota(),
    }
    render(
        "how.html", "/how/", context={"f": f, "status": status},
        title="이렇게 셉니다 — 데이터·출처·한계 | 이번 주 무대",
        description="이번 주 무대의 모든 숫자를 세는 방법, GenRank.com API v2와 KOPIS OpenAPI 경로, 이름 잇기 규칙, 오류 처리, 출처와 한계를 공개합니다.",
        og_key="how", og_kicker="이렇게 셉니다 · 데이터와 출처",
        og_title="이번 주 무대의 숫자는 어디서 오나",
        og_meta="GenRank.com의 ‘AI가 부른 이름’ × KOPIS의 ‘오늘 무대에 있나’ · 계산식과 코드 공개",
        og_stamp="방법", og_stamp_red=False, og_footer="출처: GenRank.com · 공연 정보: 공연예술통합전산망(KOPIS)",
        nav="how", priority=0.5,
    )

    # ------------------------------------------------------------------ 404
    _, ai404, _ = partition(s.today, "seoul", "all")
    render(
        "404.html", "/404.html",
        context={"top_perfs": ai404[:5]},
        title="페이지를 찾지 못했습니다 | 이번 주 무대",
        description="찾으시는 페이지가 없습니다. 오늘 서울에서 AI가 이름을 올리고 공연 중인 무대를 보여 드립니다.",
        og_key="404", og_kicker="404", og_title="이 주소의 무대는 없습니다",
        og_meta="오늘의 무대로 돌아가세요", og_stamp="404", og_stamp_red=False,
        show_curtain=bool(ai404), sitemap_add=False,
    )

    # ------------------------------------------------------------------ robots / sitemap
    (DIST / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\n"
        f"Sitemap: {s.base_url}/sitemap.xml\n",
        encoding="utf-8",
    )
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    seen = set()
    for it in sitemap:
        if it["loc"] in seen:
            continue
        seen.add(it["loc"])
        parts.append(
            f'  <url><loc>{it["loc"]}</loc><lastmod>{s.today}</lastmod>'
            f'<changefreq>{it["changefreq"]}</changefreq><priority>{it["priority"]:.1f}</priority></url>'
        )
    parts.append("</urlset>")
    (DIST / "sitemap.xml").write_text("\n".join(parts) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------ report
    report = {
        "built_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "base_url": s.base_url,
        "today": s.today,
        "week": s.week,
        "mode": {"genrank": s.genrank_mode, "kopis": s.kopis_mode},
        "pages": len(list(DIST.rglob("*.html"))),
        "sitemap_urls": len(seen),
        "ics_files": len(list((DIST / "ics").glob("*.ics"))) if (DIST / "ics").exists() else 0,
        "og_images": len(list((DIST / "og").glob("*.png"))) if (DIST / "og").exists() else 0,
        "perfs": len(s.perfs),
        "venues": len(venues_by_id),
        "findings": {k: f[k] for k in (
            "unique_entities", "matched_entities", "unmatched_entities", "state_totals",
            "ai_onstage_today_all", "ai_onstage_today_seoul", "missed_today_all", "missed_today_seoul",
            "weekend_ai_all", "weekend_ai_seoul", "price_avg", "price_min", "price_max", "price_count",
            "price_free", "price_unknown",
        )},
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[build] done pages={report['pages']} sitemap={report['sitemap_urls']} ics={report['ics_files']} og={report['og_images']}")


if __name__ == "__main__":
    main()
