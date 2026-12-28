"""이름 정규화 · 매칭 규칙.

GenRank 엔티티 이름과 KOPIS 공연명을 비교할 때 쓰는 규칙입니다(자동 퍼지 매칭 없음).

1) 정규화: 유니코드 NFKC → 소문자 → 괄호·대괄호 안 수식어 제거 → 공백·문장부호 제거.
   예: "레베카 (뮤지컬)" ↔ "레베카 [서울]" → 둘 다 "레베카"
2) `data/aliases.csv`에 사람이 승인한 쌍 → `alias`
3) 그 외 정규화 후 완전 일치 → `exact`
4) `aliases.csv`에 `alias_only` 행이 있는 엔티티(예: "겨울왕국 (뮤지컬 한국 초연)")는
   같은 이름의 지역 공연들과 섞이지 않도록 승인한 별칭만 사용합니다.
5) 위 어디에도 없으면 잇지 않습니다(화면에 "KOPIS 일정 미확인"으로 표시).
"""
from __future__ import annotations

import re
import unicodedata

_BRACKETS = re.compile(r"[\(\[\{〈<][^\)\]\}>]*[\)\]\}〉>]")
_PUNCT = re.compile(r"[\s·:;'\",\.!\?\-–—_/\\&\(\)\[\]\{\}〈〉<>]")


def norm(value: str) -> str:
    """이름 비교용 정규화 키(괄호 안 수식어·지역 제거)."""
    s = unicodedata.normalize("NFKC", value or "").lower()
    for _ in range(4):
        t = _BRACKETS.sub(" ", s)
        if t == s:
            break
        s = t
    s = _PUNCT.sub("", s)
    return s


def norm_full(value: str) -> str:
    """괄호 안 내용까지 남긴 정규화 키(별칭표에서 지역까지 지정할 때)."""
    s = unicodedata.normalize("NFKC", value or "").lower()
    s = re.sub(r"[\s·:;'\",\.!\?\-–—_/\\&]", "", s)
    return s


def first_name_key(value: str) -> str:
    """AI별 '가장 먼저 괄은 작품'을 같은 작품끼리 묶을 때 쓰는 키."""
    return norm(value)


def build_alias_index(alias_rows: list[dict]) -> dict:
    """aliases.csv 행 목록 → 매칭용 인덱스."""
    by_entity: dict[str, list[dict]] = {}
    for row in alias_rows:
        by_entity.setdefault(row["entity_slug"], []).append(row)
    return by_entity


def match_kind(entity_slug: str, entity_name: str, kopis_name: str, alias_by_entity: dict) -> str | None:
    """엔티티 ↔ 공연명 매칭 결과: 'exact' | 'alias' | None."""
    key = norm(kopis_name)
    full_key = norm_full(kopis_name)
    rows = alias_by_entity.get(entity_slug) or []
    for r in rows:
        rname = r["kopis_name"]
        # 별칭에 대괄호(지역)가 있으면 괄호 안까지 같아야 한다(예: 겨울왕국 [서울] ≠ 겨울왕국 [성남])
        if "[" in rname or "(" in rname:
            if norm_full(rname) == full_key:
                return "alias"
        elif norm(rname) == key:
            return "alias"
    if any(r.get("match_type") == "alias_only" for r in rows):
        return None
    if norm(entity_name) == key:
        return "exact"
    return None
