"""외부 공식 검색 링크 — KOPIS 일정 미확인 이름에 붙이는 검색 주소."""
from __future__ import annotations

from urllib.parse import quote


def kopis_search_url(name: str) -> str:
    """KOPIS 공연 정보 통합검색 (KOPIS relates 의 ‘KOPIS 공연 정보’와 같은 형식)."""
    return (
        "https://www.kopis.or.kr/por/db/pblprfr/pblprfr.do"
        "?menuId=MNU_00020&searchKeyword=" + quote(name)
    )


def naver_search_url(name: str) -> str:
    """네이버 통합검색 — 예매처·공식 축제 페이지로 바로 이어지는 검색."""
    return "https://search.naver.com/search.naver?query=" + quote(name)
