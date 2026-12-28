"""AI 답변 원문 발췌(excerpt) 정리 — 날것 마크다운 링크·URL 조각·괄호 잔여물 제거.

GenRank.com 응답 원문을 발췌할 때 문장이 URL·마크다운 링크 한가운데서 잘리는 경우가 있다.
화면(커튼·상세의 `AI 답변 원문 발췌`)에는 다음을 정리한 텍스트만 내보낸다.

- `[텍스트](URL)` → `텍스트` (텍스트가 도메인뿐이면 통째로 제거)
- `https://…` · `www.…` 맨 URL, 발췌 끝에서 잘린 URL 조각(`…kr/product/4712?utm_source=openai))`)
- `?utm_source=…` 같은 쿼리 조각, 빈 괄호 `()` · 짝이 맞지 않는 괄호 잔여물
- `**강조**` · `` `코드` `` · `---` 표 구분선 · `\\~` 이스케이프 · `[1, 2]` 참고 표시

빌드 파이프라인(`src/lib/data.py`의 스냅샷 로더)과 수집 스크립트(`scripts/fetch_data.py`의
`extract_excerpt`)가 같은 함수를 쓰므로 모든 페이지에 일관되게 적용된다.
"""
from __future__ import annotations

import re

# 도메인처럼만 보이는 라벨(예: nol.yanolja.com) — 마크다운 링크의 출처 표시로 판단해 통째로 버린다.
_BARE_HOST_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/?#]\S*)?$",
    re.IGNORECASE,
)

# [텍스트](URL) · ![대체](URL). 발췌가 URL 중간에서 잘려 닫는 괄호가 없어도 처리한다.
_MD_LINK_RE = re.compile(r"!?\[([^\[\]]*)\]\(\s*(?:https?://|www\.)[^\s)]*\)?", re.IGNORECASE)

# 스킴이 있는 맨 URL
_BARE_URL_RE = re.compile(r"(?:https?://|www\.)[^\s)\]]+", re.IGNORECASE)

# 스킴 없이 잘린 URL 조각들 (앞의 말줄임표 `…`는 건드리지 않는다)
_URL_FRAGMENT_RES = [
    # ….kr/product/4712?utm_source=openai  (호스트 + 경로/쿼리)
    re.compile(r"[^\s()\[\]…]*\.[a-z]{2,}(?:/[^\s()\[\]…]*|\?[^\s()\[\]…]*)", re.IGNORECASE),
    # pose/Propose.asp?utm_source=openai  (스킴 없이 파일 경로만 남은 조각)
    re.compile(r"[^\s()\[\]…]*\.(?:asp|aspx|php|jsp|html?|cgi)\b[^\s()\[\]…]*", re.IGNORECASE),
    # ?utm_source=openai · &fbclid=… 같은 쿼리 조각
    re.compile(r"[^\s()\[\]…]*[?&](?:utm_[a-z_]+|ref|fbclid|gclid|section|query)=[^\s()\[\]…]*", re.IGNORECASE),
]

_ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!~|>])")
_CITATION_RE = re.compile(r"\[\s*\d+(?:\s*,\s*\d+)*\s*\]")
_EMPHASIS_RES = [
    re.compile(r"\*\*([^*]+)\*\*"),
    re.compile(r"__([^_]+)__"),
    re.compile(r"`([^`]+)`"),
]
_HEADING_RE = re.compile(r"(?m)^\s{0,3}#{1,6}\s+")
_TABLE_RULE_RE = re.compile(r"(?:\s*:?-{3,}:?\s*)+")


def _replace_md_link(m: re.Match) -> str:
    label = m.group(1).strip()
    if not label or _BARE_HOST_RE.match(label):
        return ""
    return label


def _drop_unbalanced_parens(text: str) -> str:
    """짝이 맞지 않는 `(` `)` 잔여물을 공백으로 바꾼다(맞는 괄호쌍은 유지)."""
    out = list(text)
    stack: list[int] = []
    for i, ch in enumerate(text):
        if ch == "(":
            stack.append(i)
        elif ch == ")":
            if stack:
                stack.pop()
            else:
                out[i] = " "
    for i in stack:
        out[i] = " "
    return "".join(out)


def clean_excerpt(text: str) -> str:
    """발췌 원문에서 날것 마크다운·URL 조각을 정리한 표시용 텍스트를 돌려준다."""
    if not text:
        return ""
    x = text.replace("\u00a0", " ").strip()

    # 1) 마크다운 링크 → 라벨 (도메인뿐이면 제거)
    x = _MD_LINK_RE.sub(_replace_md_link, x)
    # 2) 남은 맨 URL·잘린 URL 조각
    x = _BARE_URL_RE.sub(" ", x)
    for rx in _URL_FRAGMENT_RES:
        x = rx.sub(" ", x)
    # 3) 이스케이프·참고 표시·강조·제목·표 구분선
    x = _ESCAPE_RE.sub(r"\1", x)
    x = _CITATION_RE.sub(" ", x)
    for rx in _EMPHASIS_RES:
        x = rx.sub(r"\1", x)
    x = _HEADING_RE.sub("", x)
    x = _TABLE_RULE_RE.sub(" ", x)
    # 4) 빈 괄호·짝 없는 괄호 잔여물
    x = re.sub(r"\(\s*\)", " ", x)
    x = _drop_unbalanced_parens(x)
    x = re.sub(r"\(\s*\)", " ", x)
    # 5) 공백·문장부호 정리
    x = re.sub(r"\s+", " ", x).strip()
    x = re.sub(r"\s+([,.;:!?])", r"\1", x)
    # 맨 앞: `… - ` 처럼 발췌 시작에 남은 구분 기호 제거
    x = re.sub(r"^…\s*[-–—·•,;:]+\s*", "… ", x)
    x = re.sub(r"^[-–—·•,;:]+\s*", "", x)
    # 맨 뒤: 남은 구분 기호 제거(말줄임표는 유지)
    x = re.sub(r"\s*[-–—·•,;:(]+\s*(…)?$", lambda m: (" " + m.group(1)) if m.group(1) else "", x)
    x = re.sub(r"\s+", " ", x).strip()
    return x
