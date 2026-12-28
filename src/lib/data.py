"""스냅샷 로딩 · 매칭 · 상태 계산.

`data/genrank/*.json`(GenRank.com 스냅샷)과 `data/kopis/*.json`(KOPIS 스냅샷)을 읽어
화면·발견 수치가 쓰는 하나의 `Snapshot` 객체로 묶습니다.
"""
from __future__ import annotations

import csv
import json
import os
import re
from datetime import date as _date, timedelta
from pathlib import Path

from .kst import is_kr_holiday, resolve_today
from .naming import build_alias_index, match_kind, norm
from .textclean import clean_excerpt

WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]
# 상태 값: 공연중 / 휴연 / 예정 / 종료 / 시간표 미확인 / KOPIS 일정 미확인
STATE_KEYS = ["공연중", "휴연", "예정", "종료", "시간표 미확인", "미등록"]


def parse_schedule(times: str) -> dict | None:
    """KOPIS dtguidance에서 요일별 회차와 공휴일(HOL) 회차를 뽑는다.

    예: '화요일 ~ 금요일(19:30), 토요일 ~ 일요일(14:00,17:00), HOL(14:00,17:00)'
    → {'월': [], '화': ['19:30'], ..., 'HOL': ['14:00', '17:00']}.
    회차 표기가 전혀 없으면 None(= 시간표 미확인).
    """
    if not times:
        return None
    t = re.sub(r"\s+", "", times)
    t = t.replace("（", "(").replace("）", ")")
    slots: dict[str, list[str]] = {w: [] for w in WEEKDAY_KO}
    slots["HOL"] = []
    found = False
    rng_pat = r"([월화수목금토일])요일~([월화수목금토일])요일\(([^)]*)\)"
    for a, b, spec in re.findall(rng_pat, t):
        found = True
        vals = [x.strip() for x in spec.split(",") if x.strip()]
        i, j = WEEKDAY_KO.index(a), WEEKDAY_KO.index(b)
        k = i
        while True:
            slots[WEEKDAY_KO[k % 7]] = vals
            if k % 7 == j:
                break
            k += 1
    t2 = re.sub(rng_pat, "", t)
    for w, spec in re.findall(r"([월화수목금토일])요일\(([^)]*)\)", t2):
        found = True
        slots[w] = [x.strip() for x in spec.split(",") if x.strip()]
    if "매일" in t and not found:
        m = re.search(r"매일\(([^)]*)\)", t)
        if m:
            vals = [x.strip() for x in m.group(1).split(",") if x.strip()]
            slots = {w: list(vals) for w in WEEKDAY_KO}
            slots["HOL"] = list(vals)
            found = True
    m = re.search(r"HOL\(([^)]*)\)", t)
    if m:
        found = True
        slots["HOL"] = [x.strip() for x in m.group(1).split(",") if x.strip()]
    return slots if found else None


def parse_date(s: str) -> _date:
    y, m, d = (int(x) for x in s.split("-"))
    return _date(y, m, d)


def fmt_date_ko(s: str, with_weekday: bool = True) -> str:
    d = parse_date(s)
    base = f"{d.month}월 {d.day}일"
    if with_weekday:
        base += f"({WEEKDAY_KO[d.weekday()]})"
    return base


def fmt_date_short(s: str) -> str:
    d = parse_date(s)
    return f"{d.month}/{d.day}"


def _latest_json(folder: Path) -> tuple[Path, dict]:
    """live.json(API 수집)이 있으면 그것을, 없으면 데모 스냅샷을 읽는다."""
    live = folder / "live.json"
    if live.exists():
        return live, json.loads(live.read_text(encoding="utf-8"))
    files = sorted(folder.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"no snapshot json in {folder}")
    p = files[-1]
    return p, json.loads(p.read_text(encoding="utf-8"))


def _is_demo(meta: dict) -> bool:
    mode = meta.get("mode")
    if mode:
        return mode == "demo"
    # 예전 스냅샷 호환: source가 public_snapshot/seed면 데모
    return meta.get("source") in ("demo", "public_snapshot", "seed") or bool(meta.get("demo"))


def _fmt_price(n: int) -> str:
    return f"{n:,}원"


class Snapshot:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.data_dir = self.root / "data"
        self.site = json.loads((self.data_dir / "site.json").read_text(encoding="utf-8"))
        self.genrank_path, self.genrank = _latest_json(self.data_dir / "genrank")
        self.kopis_path, self.kopis = _latest_json(self.data_dir / "kopis")

        # 기준일: 빌드 순간의 KST 오늘(고정 날짜 없음). 주간 창 밖이면 창 안으로 보정하고 표시한다.
        self.date_window: list[str] = list(self.site["date_window"])
        self.today, self.today_clamped = resolve_today(self.date_window, os.environ.get("SITE_TODAY"))
        self.week = self.genrank["week"]
        self.week_start = self.genrank["week_start"]
        self.measured_at = self.genrank["measured_at"]
        self.methodology = self.genrank["methodology_version"]
        self.base_url = (os.environ.get("SITE_URL") or self.site.get("base_url") or "http://localhost:4173").rstrip("/")
        self.genrank_demo = _is_demo(self.genrank)
        self.kopis_demo = _is_demo(self.kopis)
        self.is_demo = self.genrank_demo or self.kopis_demo
        self.genrank_mode = self.genrank.get("mode", "demo")
        self.kopis_mode = self.kopis.get("mode", "demo")
        self.genrank_source = self.genrank.get("source", "public_snapshot")
        self.kopis_source = self.kopis.get("source", "demo_fixture")

        # ---- regions / genres ----
        self.regions = [{"slug": r["slug"], "name": r["name"]} for r in self.site["regions"]]
        self.region_map = {r["slug"]: r for r in self.regions}
        self.region_map["all"] = {"slug": "all", "name": "전국"}
        self.genres = [{"slug": g["slug"], "name": g["name"]} for g in self.site["genres"]]
        self.genre_map = {g["slug"]: g for g in self.genres}

        # ---- models ----
        self.models = list(self.genrank["models"])
        self.model_map = {m["model_id"]: m for m in self.models}

        # ---- aliases (human approved only) ----
        self.aliases: list[dict] = []
        alias_path = self.data_dir / "aliases.csv"
        if alias_path.exists():
            with alias_path.open(encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    self.aliases.append(row)
        self._alias_by_entity = build_alias_index(self.aliases)

        # ---- venues / performances ----
        self.venues = {v["id"]: dict(v) for v in self.kopis["venues"]}
        self.perfs: list[dict] = []
        self.perf_map: dict[str, dict] = {}
        for p in self.kopis["performances"]:
            perf = dict(p)
            v = self.venues.get(perf["venue_id"], {})
            perf["venue"] = v
            perf["region_name"] = self.region_map.get(perf["region"], {}).get("name", perf["region"])
            perf["genre_name"] = self.genre_map.get(perf["genre"], {}).get("name", perf["genre"])
            perf["url"] = f"/show/{perf['id']}/"
            perf["venue_url"] = f"/venue/{perf['venue_id']}/"
            perf["ics_url"] = f"/ics/{perf['id']}.ics"
            perf["state_today"] = self._state_on(perf, self.today)
            perf["entities"] = []
            perf["best_rank"] = 999
            perf["best_mentions"] = -1
            self.perfs.append(perf)
            self.perf_map[perf["id"]] = perf

        # ---- questions / entities ----
        self.questions: list[dict] = []
        self.question_map: dict[str, dict] = {}
        self.entities: dict[str, dict] = {}
        for q in self.genrank["questions"]:
            qq = dict(q)
            qq["models"] = [
                {**self.model_map.get(m["model_id"], {"name": m["model_id"]}), **m}
                for m in q["models"]
            ]
            qq["model_map"] = {m["model_id"]: m for m in qq["models"]}
            qq["top"] = [dict(e) for e in q["top"]]
            for e in qq["top"]:
                # AI 답변 원문 발췌의 날것 마크다운 링크·URL 조각 정리 (show.html 등 여러 위치 공통)
                e["excerpt"] = clean_excerpt(e.get("excerpt", ""))
            qq["url"] = f"/q/{q['slug']}/"
            # AI별 답변 비율/개수
            ok_models = [m for m in qq["models"] if m.get("status", "ok") == "ok"]
            qq["models_ok"] = len(ok_models)
            qq["models_empty"] = [m for m in qq["models"] if m.get("status", "ok") != "ok"]
            qq["names_total"] = sum(len(m.get("names", [])) for m in ok_models)
            # AI별 첫 번째로 꼽은 작품의 다양성
            first_keys: dict[str, dict] = {}
            for m in ok_models:
                if m.get("names"):
                    k = norm(m["names"][0])
                    first_keys.setdefault(k, {"key": k, "name": m["names"][0], "models": []})["models"].append(m)
            qq["first_choices"] = list(first_keys.values())
            qq["first_choice_distinct"] = len(first_keys)

            for e in qq["top"]:
                e["genrank_url"] = e.get("genrank_url") or f"https://www.genrank.com/ko-kr/e/{e['slug']}"
                e["question_slug"] = q["slug"]
                e["question_text"] = q["text"]
                # 이 질문에서 어떤 AI가 이 작품을 말했는지(공개된 AI별 답변 목록 기준)
                terms = [t.lower() for t in e.get("match_terms", [])]
                excl = [t.lower() for t in e.get("exclude_terms", [])]
                mentioned, absent, first_models = [], [], []
                explicit_ids = e.get("mentioned_by_ids")
                for m in qq["models"]:
                    meta = self.model_map.get(m["model_id"], {"model_id": m["model_id"], "name": m["model_id"]})
                    if m.get("status", "ok") != "ok":
                        continue
                    if explicit_ids is not None:
                        # API 응답(responses[].entities)에서 직접 판정한 경우
                        hit = m["model_id"] in explicit_ids
                        if hit and e.get("id") and m.get("first_entity_id") == e.get("id"):
                            first_models.append(meta)
                    else:
                        hit = False
                        for i, nm in enumerate(m.get("names", [])):
                            low = nm.lower()
                            if any(t in low for t in terms) and not any(x in low for x in excl):
                                hit = True
                                if i == 0:
                                    first_models.append(meta)
                                break
                    (mentioned if hit else absent).append(meta)
                e["mentioned_by"] = mentioned
                e["absent_by"] = absent
                e["first_by"] = first_models
                e["ai_answered"] = len(mentioned) + len(absent)
                e["ai_mentioned"] = len(mentioned)

                ent = self.entities.setdefault(e["slug"], {
                    "slug": e["slug"],
                    "name": e["name"],
                    "genrank_url": e["genrank_url"],
                    "links": [],
                    "perf_ids": [],
                    "match_type": None,
                })
                ent["links"].append({
                    "question_slug": q["slug"],
                    "question_text": q["text"],
                    "question_url": qq["url"],
                    "genrank_question_url": qq["genrank_url"],
                    "rank": e["rank"],
                    "mentions": e["mentions"],
                    "of": e["of"],
                    "score": e["score"],
                    "previous_rank": e["previous_rank"],
                    "trend": e["trend"],
                    "ai_mentioned": e["ai_mentioned"],
                    "ai_answered": e["ai_answered"],
                    "mentioned_by": mentioned,
                    "absent_by": absent,
                    "first_by": first_models,
                    "excerpt": clean_excerpt(e.get("excerpt", "")),
                    "excerpt_model": e.get("excerpt_model", ""),
                })

            self.questions.append(qq)
            self.question_map[q["slug"]] = qq

        # ---- match entities ↔ performances (normalized exact or approved alias only) ----
        for ent_slug, ent in self.entities.items():
            for perf in self.perfs:
                mtype = match_kind(ent_slug, ent["name"], perf["name"], self._alias_by_entity)
                if mtype:
                    perf["entities"].append({"slug": ent_slug, "name": ent["name"], "match_type": mtype})
                    ent["perf_ids"].append(perf["id"])
                    if ent["match_type"] != "alias":
                        ent["match_type"] = mtype
                    link0 = ent["links"][0]
                    perf["best_mentions"] = max(perf["best_mentions"], link0["mentions"])
                    perf["best_rank"] = min(perf["best_rank"], link0["rank"])

        # ---- 정렬 · 이번 주 언급과 최근 4주 누적 순위 분리 ----
        for ent in self.entities.values():
            # 이번 주 AI 답변에 이름을 올린 질문(link)을 먼저, 그다음 순위·언급 순.
            ent["links"].sort(key=lambda l: (0 if l["ai_mentioned"] > 0 else 1, l["rank"], -l["mentions"]))
            ent["primary"] = ent["links"][0]
            ent["ai_mentioned_max"] = max(l["ai_mentioned"] for l in ent["links"])
            ent["ai_answered_max"] = max(l["ai_answered"] for l in ent["links"])
            # 이번 주 AI 6곳 답변에서 한 곳 이상 이름을 올렸는가(최근 4주 누적 순위만 있는 0/6 과 구분)
            ent["is_this_week"] = ent["ai_mentioned_max"] > 0

        for perf in self.perfs:
            perf["week_entities"] = [pe for pe in perf["entities"] if self.entities[pe["slug"]].get("is_this_week")]
            perf["is_ai"] = bool(perf["week_entities"])  # 이번 주 AI 추천 공연(0/6 누적 전용은 절대 포함하지 않음)
            perf["is_cumulative_only"] = bool(perf["entities"]) and not perf["is_ai"]
            if perf["week_entities"]:
                e0 = self.entities[perf["week_entities"][0]["slug"]]
                perf["primary_entity"] = e0
                perf["best_rank"] = e0["primary"]["rank"]
                perf["best_mentions"] = e0["primary"]["mentions"]
            elif perf["entities"]:
                perf["primary_entity"] = self.entities[perf["entities"][0]["slug"]]
                perf["best_rank"] = perf["primary_entity"]["primary"]["rank"]
                perf["best_mentions"] = perf["primary_entity"]["primary"]["mentions"]
            else:
                perf["primary_entity"] = None

        # ---- 요일별·공휴일별 공연 시간(dtguidance)으로 '오늘 실제 공연이 있나'를 판정 ----
        self._schedules = {p["id"]: parse_schedule(p.get("times", "")) for p in self.perfs}
        for perf in self.perfs:
            perf["time_known"] = self._schedules.get(perf["id"]) is not None
            perf["state_today"] = self.state_on(perf, self.today)
            perf["state_today_label"] = self.day_state_label(perf, self.today)
        for ent in self.entities.values():
            ent["state_today"] = self.entity_state_on(ent, self.today)
            ent["state_today_label"] = self.entity_state_label(ent["state_today"])

        # ---- category rankings ----
        self.categories = []
        for c in self.genrank.get("categories", []):
            cc = dict(c)
            cc["url"] = f"/q/category/{c['key']}/" if False else None
            cc["genrank_url"] = c.get("genrank_url") or f"https://www.genrank.com/ko-kr/c/{c['key']}"
            self.categories.append(cc)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _state_on(perf: dict, day: str) -> str:
        if day < perf["start"]:
            return "01"
        if day > perf["end"]:
            return "03"
        return "02"

    def runs_on(self, perf: dict, day: str) -> bool:
        """그 날짜에 실제 회차가 있는가: 기간 안 + 그 날(공휴일이면 HOL) 회차가 있는가."""
        if not (perf["start"] <= day <= perf["end"]):
            return False
        return bool(self.slots_on(perf, day))

    def slots_on(self, perf: dict, day: str) -> list[str]:
        """그 날짜의 회차 목록. 시간표를 해석할 수 없으면 빈 목록."""
        sched = getattr(self, "_schedules", {}).get(perf["id"])
        if sched is None:
            return []
        if is_kr_holiday(day) and sched.get("HOL"):
            return list(sched["HOL"])
        wd = WEEKDAY_KO[parse_date(day).weekday()]
        return list(sched.get(wd, []))

    def state_on(self, perf: dict, day: str) -> str:
        """02 공연중 · 00 휴연(기간 안, 그 날 회차 없음) · 01 예정 · 03 종료 · 04 시간표 미확인"""
        if day < perf["start"]:
            return "01"
        if day > perf["end"]:
            return "03"
        if not self._schedules.get(perf["id"]):
            return "04"
        return "02" if self.runs_on(perf, day) else "00"

    def time_on(self, perf: dict, day: str) -> str:
        """그 날짜의 회차 시간(예: '19:30' 또는 '14:00, 19:00'). 파싱할 수 없으면 ''."""
        return ", ".join(self.slots_on(perf, day))

    def state_label(self, state: str) -> str:
        return {"02": "공연중", "00": "휴연", "01": "공연 예정", "03": "종료", "04": "시간표 미확인"}[state]

    def day_state_label(self, perf: dict, day: str) -> str:
        if day < perf["start"]:
            return "공연 예정"
        if day > perf["end"]:
            return "종료"
        if not self._schedules.get(perf["id"]):
            return "시간표 미확인"
        if self.runs_on(perf, day):
            return "공연중"
        return "휴연"

    @staticmethod
    def entity_state_label(state: str) -> str:
        return {
            "공연중": "공연중", "휴연": "휴연", "예정": "공연 예정", "종료": "종료",
            "시간표 미확인": "시간표 미확인", "미등록": "KOPIS 일정 미확인",
        }.get(state, state)

    def entity_state_on(self, ent: dict, day: str) -> str:
        """공연중(그 날 회차 있음) / 휴연(기간 안이지만 그 날 회차 없음) / 예정 / 종료 / 시간표 미확인 / 미등록"""
        if not ent["perf_ids"]:
            return "미등록"
        perfs = [self.perf_map[pid] for pid in ent["perf_ids"]]
        if any(self.runs_on(p, day) for p in perfs):
            return "공연중"
        in_period = [p for p in perfs if p["start"] <= day <= p["end"]]
        if in_period:
            if any(self._schedules.get(p["id"]) for p in in_period):
                return "휴연"
            return "시간표 미확인"
        if any(day < p["start"] for p in perfs):
            return "예정"
        return "종료"

    def entity_perfs_on(self, ent: dict, day: str) -> list[dict]:
        return [self.perf_map[pid] for pid in ent["perf_ids"] if self.runs_on(self.perf_map[pid], day)]

    def filter_perfs(self, day: str, region: str = "all", genre: str = "all") -> list[dict]:
        out = []
        for p in self.perfs:
            if not self.runs_on(p, day):
                continue
            if region != "all" and p["region"] != region:
                continue
            if genre != "all" and p["genre"] != genre:
                continue
            out.append(p)
        return out

    @staticmethod
    def sort_perfs(perfs: list[dict]) -> list[dict]:
        return sorted(perfs, key=lambda p: (0 if p["is_ai"] else 1, p["best_rank"], -p["best_mentions"], p["name"]))

    def dates_with_counts(self, region: str = "all", genre: str = "all", ai_only: bool = False) -> list[dict]:
        out = []
        for d in self.date_window:
            ps = self.filter_perfs(d, region, genre)
            if ai_only:
                ps = [p for p in ps if p["is_ai"]]
            out.append({"date": d, "count": len(ps)})
        return out

    def nearest_dates(self, day: str, region: str, genre: str, ai_only: bool = True) -> list[dict]:
        """빈 결과일 때 대안 날짜: 같은 지역·장르에서 공연이 있는 가장 가까운 날짜 순."""
        base = parse_date(day)
        cands = []
        for d in self.date_window:
            if d == day:
                continue
            ps = self.filter_perfs(d, region, genre)
            if ai_only:
                ps = [p for p in ps if p["is_ai"]]
            if ps:
                cands.append({"date": d, "count": len(ps), "distance": abs((parse_date(d) - base).days)})
        cands.sort(key=lambda x: (x["distance"], x["date"]))
        return cands[:3]

    def ai_question_counts(self, day: str) -> dict:
        """질문별 · 오늘 기준 top10 상태 집계."""
        out = {}
        for q in self.questions:
            states = {k: 0 for k in STATE_KEYS}
            for e in q["top"]:
                ent = self.entities[e["slug"]]
                states[self.entity_state_on(ent, day)] += 1
            out[q["slug"]] = states
        return out

    def missed_perfs(self, day: str, region: str = "all", genre: str = "all") -> list[dict]:
        """KOPIS에는 공연 중이지만 이번 주 GenRank 질문 top10 어디에도 없는 공연(누적 순위 전용 0/6은 제외)."""
        return [p for p in self.filter_perfs(day, region, genre) if not p["entities"]]

    def cumulative_perfs(self, day: str, region: str = "all", genre: str = "all") -> list[dict]:
        """KOPIS에는 공연 중이고 최근 4주 GenRank 순위(top10)에는 있지만 이번 주 AI 답변에는 0곳인 공연."""
        return [p for p in self.filter_perfs(day, region, genre) if p["is_cumulative_only"]]

    def unknown_time_perfs(self, day: str, region: str = "all", genre: str = "all") -> list[dict]:
        """기간 안이지만 KOPIS 공연시간표(dtguidance)가 없어 그 날 회차를 확인할 수 없는 공연."""
        out = []
        for p in self.perfs:
            if p["time_known"]:
                continue
            if not (p["start"] <= day <= p["end"]):
                continue
            if region != "all" and p["region"] != region:
                continue
            if genre != "all" and p["genre"] != genre:
                continue
            out.append(p)
        return out

    def matched_entity_count(self) -> tuple[int, int]:
        total = len(self.entities)
        matched = sum(1 for e in self.entities.values() if e["perf_ids"])
        return matched, total

    def day_short(self, day: str) -> str:
        """회차 표시용 날짜 말머리: 오늘이면 ‘오늘’, 아니면 ‘12.30’."""
        if day == self.today:
            return "오늘"
        d = parse_date(day)
        return f"{d.month}.{d.day}"

    @staticmethod
    def is_holiday(day: str) -> bool:
        return is_kr_holiday(day)

    def week_label(self) -> str:
        return f"{self.week}주 ({self.measured_at} 측정)"

    def date_tabs(self) -> list[dict]:
        """홈 필터용 날짜 탭 정보(오늘/이번 토요일/이번 일요일 표시 포함)."""
        out = []
        for d in self.date_window:
            dd = parse_date(d)
            wd = WEEKDAY_KO[dd.weekday()]
            tag = ""
            delta = (dd - parse_date(self.today)).days
            if d == self.today:
                tag = "오늘"
            elif delta == -1:
                tag = "어제"
            elif dd.weekday() == 5 and 0 < delta <= 6:
                tag = "이번 토요일"
            elif dd.weekday() == 6 and 0 < delta <= 6:
                tag = "이번 일요일"
            if is_kr_holiday(d):
                tag = f"{tag}·공휴일" if tag else "공휴일"
            out.append({
                "date": d,
                "month_day": f"{dd.month}.{dd.day}",
                "weekday": wd,
                "tag": tag,
                "is_today": d == self.today,
                "is_weekend": dd.weekday() >= 5,
            })
        return out

    def price_label(self, perf: dict) -> str:
        pf = perf.get("price_from")
        if pf is None:
            return "가격 확인 필요"
        if pf <= 0:
            return "무료"
        return f"{_fmt_price(pf)}~"
