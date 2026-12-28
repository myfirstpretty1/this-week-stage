"""캘린더(.ics) 생성 — 외부 라이브러리 없이 RFC 5545 최소 형식."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def _escape(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n").strip()


def _parse_time(perf: dict, day: str) -> tuple[int, int]:
    times = perf.get("times") or ""
    found = re.findall(r"(\d{1,2}):(\d{2})", times)
    pairs = [(int(h), int(m)) for h, m in found if int(h) < 24]
    d = date.fromisoformat(day)
    weekend = d.weekday() >= 5
    if weekend:
        for h, m in pairs:
            if 13 <= h <= 17:
                return h, m
    else:
        for h, m in pairs:
            if 18 <= h <= 20:
                return h, m
    return pairs[0] if pairs else ((15, 0) if weekend else (19, 30))


def build_ics(perf: dict, day: str, venue: dict | None = None, base_url: str = "") -> str:
    venue = venue or {}
    d = date.fromisoformat(day)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//이번 주 무대//This Week Stage//KO",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape('이번 주 무대 — ' + perf['name'])}",
        "BEGIN:VEVENT",
    ]
    if perf.get("genre") == "festival":
        lines += [
            f"UID:{perf['id']}-{day.replace('-', '')}@this-week-stage",
            "DTSTAMP:" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            f"DTSTART;VALUE=DATE:{day.replace('-', '')}",
            f"DTEND;VALUE=DATE:{(d + timedelta(days=1)).strftime('%Y%m%d')}",
        ]
    else:
        h, m = _parse_time(perf, day)
        start = datetime(d.year, d.month, d.day, h, m, tzinfo=KST)
        end = start + timedelta(minutes=max(perf.get("runtime_min") or 100, 30))
        lines += [
            f"UID:{perf['id']}-{day.replace('-', '')}@this-week-stage",
            "DTSTAMP:" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            f"DTSTART;TZID=Asia/Seoul:{start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND;TZID=Asia/Seoul:{end.strftime('%Y%m%dT%H%M%S')}",
        ]
    lines += [
        f"SUMMARY:{_escape(perf['name'])}",
        f"LOCATION:{_escape((venue.get('name') or perf.get('venue_name', '')) + ' · ' + (venue.get('address') or ''))}",
        f"DESCRIPTION:{_escape(perf.get('story', '')[:300])}",
    ]
    if base_url:
        lines.append(f"URL:{base_url}/show/{perf['id']}/")
    lines += [
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(lines)
