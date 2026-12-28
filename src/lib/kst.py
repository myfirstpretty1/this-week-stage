"""한국 표준시(KST) 기준일 · 공휴일 달력.

- `today` 는 빌드 순간의 KST 날짜에서 자동으로 계산한다(고정 날짜 없음).
  환경변수 SITE_TODAY 로만 덮어쓸 수 있다(테스트·재현용).
- KOPIS `dtguidance` 의 `HOL(...)` 회차는 아래 공휴일 표에 있는 날에 적용한다.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), name="KST")

# 대한민국 공휴일 (관공서의 공휴일에 관한 규정 · 대체공휴일 포함)
# 이 스냅샷 주간(2026-12-28 ~ 2027-01-03)에 해당하는 날: 2026-12-25(성탄절), 2027-01-01(신정).
# 나머지는 같은 해·인접 연도의 참고용 목록이다.
KR_PUBLIC_HOLIDAYS: frozenset[str] = frozenset({
    # 2025
    "2025-01-01", "2025-01-27", "2025-01-28", "2025-01-29", "2025-01-30",
    "2025-03-01", "2025-03-03", "2025-05-05", "2025-05-06", "2025-06-03",
    "2025-06-06", "2025-08-15", "2025-10-03", "2025-10-05", "2025-10-06",
    "2025-10-07", "2025-10-08", "2025-10-09", "2025-12-25",
    # 2026
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18",
    "2026-03-01", "2026-03-02", "2026-05-05", "2026-05-24", "2026-05-25",
    "2026-06-06", "2026-08-15", "2026-08-17", "2026-09-24", "2026-09-25",
    "2026-09-26", "2026-10-03", "2026-10-05", "2026-10-09", "2026-12-25",
    # 2027 (스냅샷 주간에 드는 신정)
    "2027-01-01",
})


def kst_now() -> datetime:
    return datetime.now(KST)


def kst_today_str() -> str:
    """지금 시각의 KST 날짜(YYYY-MM-DD)."""
    return kst_now().date().isoformat()


def is_kr_holiday(day: str) -> bool:
    """그 날짜가 대한민국 공휴일인가."""
    return day in KR_PUBLIC_HOLIDAYS


def resolve_today(date_window: list[str], override: str | None = None) -> tuple[str, bool]:
    """기준일을 정한다: SITE_TODAY → KST 오늘 → 주간 창 안으로 맞춤.

    반환: (today, 주간 창 밖이라 보정했는지)
    """
    raw = (override or "").strip() or kst_today_str()
    if not date_window:
        return raw, False
    if raw in date_window:
        return raw, False
    if raw < date_window[0]:
        return date_window[0], True
    return date_window[-1], True
