"""매일 실행: DART 등에서 공개 정보를 모아 data/*.json 을 만든다.

단계 (호출이 적고 중요한 것부터, 하루 예산 안에서 진행 → 다 못 하면 다음 날 이어서)
 1. 상장사 목록: 최근 6개월 정기공시(list.json pblntf_ty=A) 제출 회사 중 유가·코스닥·코넥스  (주 1회)
 2. 재무: 다중회사 주요계정(fnlttMultiAcnt, 100개씩)                                     (주 1회)
 3. 주요사항보고서 이벤트: 최근 3년 CB·BW·EB·유상증자·자사주취득 결정 (list.json B001)       (매일, 증분)
 4. 공모 진행: 증권신고서(지분증권) 제출 비상장사 (list.json C001, estkRs)                  (매일)
 5. 회사별 상세: 기업개황, 현금, 최대주주, 임원(대표 나이), 주식총수, 직원, 회사채, 배당, 감사인,
    최대주주 변동, 이벤트 금액 — 오래된 것부터 예산만큼
 6. 지난 3년 공모 기업 보호예수 (원문, 남는 시간에 이어서)
 7. 금융상품 주석: 서울·경기 상장사의 최근 정기보고서·사업보고서 원문에서 ELS·ELB·발행어음·IMA·RP·MMF 등
    보유 내역 (새 보고서가 나올 때만 다시 읽음, 남는 시간에 이어서)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import fin as FN
import biz as BZ
import val as VAL
import parse as P
from corpinfo import CorpInfo, CorpInfoError
from dart import BudgetExceeded, Dart, DartError, windows
from marketcap import SOURCE as CAP_SOURCE, CapError, MarketCap

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ANNUAL = "11011"
MARKETS = {"Y": "코스피", "K": "코스닥", "N": "코넥스"}
HOLDER_VERSION = 2  # 최대주주 지분 계산 방식 버전
COMPANY_VERSION = 2  # 기업개황에서 받는 항목 버전 (2: 홈페이지·IR·대표번호 추가)
CI_VERSION = 2  # 금융위원회 기업기본정보에서 받는 항목 버전 (2: 상장일 추가)
DOC_VERSION = 3  # 공모 원문에서 읽는 항목 버전 (1: 수요예측·보호예수·기관 확약·상장일, 2: 표 모양 두 가지·확약 표, 3: TE 칸·누적 유통표·구분 이름)
LOCK_KEEP_DAYS = 3 * 365 + 60  # 상장한 공모 회사는 보호예수(최대 3년) 동안 남겨 둠
FIN_REGIONS = ("서울", "경기")  # 금융상품 주석 탐색 지역 (사용자 결정 2026-12-06: 서울+경기 상장사 먼저)
FIN_MINOR = 1  # 작은 규칙 수정 — 올리면 다시 읽되, 다시 읽기 전까지는 예전 결과를 계속 보여 줌
FIN_VERSION = 4  # 금융상품 읽는 규칙 버전 — 올리면 모두 다시 읽음 (2: 별도 주석·미사용자금만, 3: 금융업 없는 그룹은 연결·기타 재무도, 4: 확정급여 주석 제외 보강)
VAL_DAILY = 7000  # 적정가치 계산 재료: 하루 DART 호출 상한 (CRM 자동채움·매일 수집과 하루 2만 건을 나눠 씀)
LOCK_VERSION = 3  # 지난 공모 판정 규칙 버전 — 올라가면 해당 판정만 한 번 다시 봄
# (2: 수요예측 낱말 없이도 IPO → "no" 다시, 3: 비상장 때 공모 건너뛰기·상장일 오타 → "old" 다시)

log_lines: list[str] = []


def log(s: str) -> None:
    print(s, flush=True)
    log_lines.append(s)


def safe_msg(e: Exception) -> str:
    """오류 문구 (공개 로그라 키·주소는 지움)"""
    t = re.sub(r"(?i)(servicekey|crtfc_key)=[^&\s'\"]+", r"\1=***", str(e))
    return re.sub(r"https?://\S+", "(주소 생략)", t)[:160]


def load(name: str, default):
    p = DATA / name
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return default


def save(name: str, obj) -> None:
    DATA.mkdir(exist_ok=True)
    tmp = DATA / (name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(DATA / name)


def fiscal_year(today: dt.date) -> int:
    """사업보고서가 대부분 나와 있는 최근 사업연도 (3월 말 제출)"""
    return today.year - 1 if today.month >= 4 else today.year - 2


def safe(fn, *a):
    """원문 모양이 특이해도 전체 수집은 멈추지 않게"""
    try:
        return fn(*a)
    except Exception as e:  # noqa: BLE001
        log(f"  원문 읽기 건너뜀({fn.__name__}: {type(e).__name__})")
        return None


def quarters(start: dt.date, end: dt.date) -> list[tuple[str, dt.date, dt.date]]:
    """달력 분기 단위 (이름이 날마다 바뀌지 않게) → [("2026Q4", 시작, 끝), …]"""
    out = []
    y, q = start.year, (start.month - 1) // 3
    while True:
        a = dt.date(y, q * 3 + 1, 1)
        if a > end:
            return out
        nxt = dt.date(y + (q == 3), (q + 1) % 4 * 3 + 1, 1)
        out.append((f"{y}Q{q + 1}", a, min(nxt - dt.timedelta(days=1), end)))
        y, q = (y + 1, 0) if q == 3 else (y, q + 1)


def release_events(r: dict, lst: str | None) -> list[list] | None:
    """보호예수 해제 예정일 = 상장일 + 기간 → [[날짜, 구분, 기간, 주식수, 지분율], …]"""
    if not lst:
        return None
    out = [[P.add_period(lst, c[2], c[3]), c[0], c[1], c[4], c[5]] for c in P.tidy_lockup(r.get("lk")) or []]
    if not out:  # 표를 못 읽었으면 요약 문장(구분 없이 합계)
        out = [[P.add_period(lst, c[1], c[2]), "합계", c[0], c[3], c[4]] for c in (r.get("lkt") or [])[1:]]
    out += [[P.add_period(lst, c[1], c[2]), "기관투자자 확약", c[0], c[3], None] for c in r.get("inst") or []]
    return sorted(out) or None


def report_key(v: list) -> tuple:
    """정기보고서 [접수일, 보고서명, 접수번호] 비교: 보고 기간이 최근인 것 → 늦게 낸 것
    (몇 년 전 보고서의 [기재정정]을 요즘 내도 '최근 보고서'가 되지 않게)"""
    return (FN.base_date(v[1]) or "", v[0], v[2])


def days_since(iso: str | None, today: dt.date) -> int:
    if not iso:
        return 10**6
    return (today - dt.date.fromisoformat(iso[:10])).days


class TimeUp(Exception):
    pass


class Builder:
    def __init__(self, dart: Dart, corpinfo: CorpInfo | None, today: dt.date):
        self.d = dart
        self.ci = corpinfo
        self.today = today
        self.fy = fiscal_year(today)
        self.state = load("state.json", {})
        self.cos: dict[str, dict] = load("companies.json", {})  # corp_code → 회사 기록(내부용 포함)
        self.events: dict[str, list] = load("events.json", {})  # rcept_no → [corp_code, 날짜, 유형]
        self.ipo: dict[str, dict] = load("ipo_state.json", {})
        self.lock: dict = load("lockup_state.json", {})  # 지난 3년 공모 기업 보호예수 (cand: 후보, cos: 확인 결과, win: 조회한 분기)
        self.deadline: float | None = None
        self.mc: MarketCap | None = None
        self.fin_max: int | None = None  # 시험 실행용: 이번에 읽을 회사 수 상한
        self.val: dict[str, dict] = load("val_state.json", {})  # 적정가치 계산 재료 (corp_code → 연도별 공시 숫자)
        self.val_max: int | None = None
        self.val_debug: set[str] = set()  # (임시 점검) 종목코드 — 계정 이름을 로그에 찍고 다시 받음

    # 0. 시가총액 (공공데이터포털, DART 호출 아님)
    def market_caps(self) -> None:
        if not self.mc:
            return
        try:
            d, caps = self.mc.latest(self.today)
        except CapError as e:
            log(f"- ⚠️ 시총을 못 받았습니다: {e} (어제 값 유지)")
            return
        n = 0
        for r in self.cos.values():
            v = caps.get(r.get("s", ""))
            r["cap"] = v
            n += v is not None
        self.state["cap_date"] = d
        log(f"- 시총({d[:4]}-{d[4:6]}-{d[6:]} 종가): {n:,}곳")

    # 1. 상장사 목록
    def universe(self) -> None:
        has_lr = all(v.get("lr") for v in self.cos.values() if not v.get("_gone")) if self.cos else False
        if days_since(self.state.get("universe"), self.today) < 7 and self.cos and has_lr:
            return
        seen: dict[str, dict] = {}
        for cls in MARKETS:
            for a, b in windows(self.today - dt.timedelta(days=180), self.today):
                for r in self.d.search(a, b, pblntf_ty="A", corp_cls=cls):
                    if not r.get("stock_code"):
                        continue
                    rec = seen.setdefault(r["corp_code"], {"n": r.get("corp_name", ""), "s": r["stock_code"], "m": cls})
                    per = P.report_period(r.get("report_nm", ""))
                    cand = [r["rcept_dt"], r.get("report_nm", ""), r["rcept_no"]]
                    if per and (not rec.get("lr") or report_key(cand) >= report_key(rec["lr"])):
                        rec["lr"] = cand
                        rec["_lrp"] = list(per)
        if len(seen) < 1000:  # 이상하게 적으면 덮어쓰지 않음
            log(f"- ⚠️ 상장사 목록이 {len(seen)}곳뿐이라 갱신하지 않았습니다")
            return
        for code in list(self.cos):
            if code not in seen:
                self.cos[code]["_gone"] = True
        for code, v in seen.items():
            rec = self.cos.setdefault(code, {})
            rec.update(v)
            rec.pop("_gone", None)
        self.state["universe"] = self.today.isoformat()
        log(f"- 상장사 목록: {len(seen):,}곳")

    def active(self) -> list[str]:
        return sorted(c for c, v in self.cos.items() if not v.get("_gone"))

    # 2. 재무 (다중회사)
    def financials(self) -> None:
        key = f"{self.fy}"
        if self.state.get("fin_year") == key and self.state.get("fin_v") == 2 and days_since(self.state.get("fin"), self.today) < 7:
            return
        codes = self.active()
        n = 0
        for i in range(0, len(codes), 100):
            rows = self.d.rows("fnlttMultiAcnt.json", corp_code=",".join(codes[i : i + 100]), bsns_year=self.fy, reprt_code=ANNUAL)
            by_stock = P.multi_financials(rows)
            for c in codes[i : i + 100]:
                f = by_stock.get(self.cos[c].get("s", ""))
                if f:
                    self.cos[c].update({k: f.get(k) for k in ("rev", "op", "ni", "ta", "tl", "te", "opm", "dr")})
                    self.cos[c]["fy"] = self.fy
                    n += 1
        # 사업보고서가 없는 회사(신규상장 등)는 최근 분기·반기 보고서로
        groups: dict[tuple, list[str]] = {}
        for c in codes:
            r = self.cos[c]
            if r.get("fy") == self.fy and not r.get("fyl"):
                continue
            per = r.get("_lrp")
            if per and per[1] != ANNUAL:
                groups.setdefault(tuple(per), []).append(c)
        q = 0
        for (y, code), cs in groups.items():
            for i in range(0, len(cs), 100):
                rows = self.d.rows("fnlttMultiAcnt.json", corp_code=",".join(cs[i : i + 100]), bsns_year=y, reprt_code=code)
                by_stock = P.multi_financials(rows, cumulative=True)
                for c in cs[i : i + 100]:
                    f = by_stock.get(self.cos[c].get("s", ""))
                    if f:
                        self.cos[c].update({k: f.get(k) for k in ("rev", "op", "ni", "ta", "tl", "te", "opm", "dr")})
                        self.cos[c]["fy"] = self.fy
                        self.cos[c]["fyl"] = P.period_label(y, code) + (" · 손익 누적" if code != ANNUAL else "")
                        q += 1
        self.state.update(fin_year=key, fin=self.today.isoformat(), fin_v=2)
        log(f"- 재무({self.fy} 사업보고서): {n:,}곳" + (f", 분기·반기 보고서로 보완: {q:,}곳" if q else ""))

    # 3. 주요사항보고서 이벤트
    def scan_events(self) -> None:
        start = self.today - dt.timedelta(days=3 * 365 + 10)
        until = self.state.get("events_until")
        if until:
            start = max(start, dt.date.fromisoformat(until) - dt.timedelta(days=7))
        added = 0
        for a, b in windows(start, self.today):
            for r in self.d.search(a, b, pblntf_ty="B", pblntf_detail_ty="B001", last_reprt_at="Y"):
                t = P.event_type(r.get("report_nm", ""))
                if t and r["rcept_no"] not in self.events:
                    self.events[r["rcept_no"]] = [r["corp_code"], r["rcept_dt"], t]
                    added += 1
            self.state["events_until"] = b.isoformat()
        cutoff = (self.today - dt.timedelta(days=3 * 365 + 10)).strftime("%Y%m%d")
        self.events = {k: v for k, v in self.events.items() if v[1] >= cutoff}
        log(f"- 주요사항보고서(CB·BW·EB·유증·자사주): 새로 {added}건, 보관 {len(self.events):,}건")

    # 4. 공모 진행 회사
    def scan_ipo(self) -> None:
        start = self.today - dt.timedelta(days=270)
        filers: dict[str, dict] = {}
        for a, b in windows(start, self.today):
            for r in self.d.search(a, b, pblntf_ty="C", pblntf_detail_ty="C001", corp_cls="E"):
                if not P.is_equity_registration(r.get("report_nm", "")):  # 일괄신고서·채무증권 등 제외
                    continue
                f = filers.setdefault(r["corp_code"], {"n": r.get("corp_name", ""), "first": r["rcept_dt"]})
                f["first"] = min(f["first"], r["rcept_dt"])
        for code, f in filers.items():
            rec = self.ipo.setdefault(code, {})
            rec.update(n=f["n"], first=f["first"])
            if days_since(rec.get("_upd"), self.today) < 1:
                continue
            reps = self.d.rows("list.json", corp_code=code, bgn_de=f["first"], pblntf_ty="C", page_count=100)
            rec["reports"] = [[r["rcept_dt"], r["report_nm"], r["rcept_no"]] for r in reps]
            info = self.d.get("company.json", corp_code=code)
            rec["cls"] = info.get("corp_cls")
            rec["listed"] = info.get("corp_cls") in MARKETS
            rec["stock"] = info.get("stock_code") or ""
            rec["ceo"] = info.get("ceo_nm")
            rec["ind_code"] = info.get("induty_code")
            rec.update(P.contacts(info))
            data = self.d.get("estkRs.json", corp_code=code, bgn_de=f["first"], end_de=self.today.strftime("%Y%m%d"))
            groups = {g.get("title"): g.get("list") or [] for g in data.get("group", [])} if data else {}
            gen = (groups.get("일반사항") or [{}])[-1]
            kinds = groups.get("증권의종류") or []
            under = groups.get("인수인정보") or []
            rec["sbd"] = P.dates_in(gen.get("sbd", ""))
            rec["pymd"] = (P.dates_in(gen.get("pymd", "")) or [None])[0]
            k = kinds[-1] if kinds else {}
            rec["price"] = P.num(k.get("slprc"))
            rec["total"] = P.eok(k.get("slta"))
            leads = [u.get("actnmn", "").strip() for u in under if "대표" in (u.get("actsen") or "")]
            rec["lead"] = sorted(set(x for x in leads if x)) or sorted(set(u.get("actnmn", "").strip() for u in under if u.get("actnmn")))[:3]
            rec["_upd"] = self.today.isoformat()
        # 검색에서 빠진 진행 중 회사(상장하면 비상장 검색에서 빠짐) → 기업개황으로 상장 여부, 실적보고서 전이면 공시 목록도
        for code, rec in self.ipo.items():
            reps = rec.get("reports") or []
            has_res = any("증권발행실적보고서" in x[1] for x in reps)
            if code in filers or days_since(rec.get("_upd"), self.today) < 1 or any("철회" in x[1] for x in reps):
                continue
            if rec.get("listed") and has_res:
                continue  # 상장·실적보고서까지 끝난 회사는 더 부르지 않음
            try:
                info = self.d.get("company.json", corp_code=code)
                if not has_res and rec.get("first"):
                    got = self.d.rows("list.json", corp_code=code, bgn_de=rec["first"], pblntf_ty="C", page_count=100)
                    if got:
                        rec["reports"] = [[r["rcept_dt"], r["report_nm"], r["rcept_no"]] for r in got]
            except DartError:
                continue
            rec["cls"] = info.get("corp_cls")
            rec["listed"] = info.get("corp_cls") in MARKETS
            rec["stock"] = info.get("stock_code") or rec.get("stock") or ""
            rec.update(P.contacts(info))
            rec["_upd"] = self.today.isoformat()
        # 원문: 수요예측 일시·보호예수(의무보유)·기관 확약·상장일 — 해당 공시가 바뀔 때만 다시 읽음
        for rec in self.ipo.values():
            self.ipo_docs(rec)
        # 공모주가 아닌 기록(예전 기준으로 들어온 일괄신고서 등) 정리. 상장한 회사는 보호예수 기간 동안, 철회 등은 60일 뒤 정리
        for code in list(self.ipo):
            r = self.ipo[code]
            reps = r.get("reports")
            if reps is not None and not any(P.is_equity_registration(x[1]) for x in reps):
                del self.ipo[code]
                continue
            if code in filers:
                continue
            withdrawn = any("철회" in x[1] for x in reps or [])
            if r.get("listed") and not withdrawn:
                base = r.get("lst") or r.get("pymd") or (f"{r['first'][:4]}-{r['first'][4:6]}-{r['first'][6:8]}" if r.get("first") else None)
                if days_since(base, self.today) > LOCK_KEEP_DAYS:
                    del self.ipo[code]
            elif not r.get("sbd") or days_since(r.get("_upd"), self.today) > 60:
                del self.ipo[code]
        log(f"- 공모(증권신고서 지분증권, 비상장사): {len(filers)}곳")

    def ipo_docs(self, rec: dict) -> None:
        """최근 투자설명서(없으면 증권신고서)와 증권발행실적보고서 원문을 읽는다. 공시가 바뀌었을 때만."""
        reps = rec.get("reports") or []
        mains = [x for x in reps if ("투자설명서" in x[1] and "일괄" not in x[1]) or P.is_equity_registration(x[1])]
        results = [x for x in reps if "증권발행실적보고서" in x[1] and "합병" not in x[1]]
        main = max(mains, key=lambda x: (x[0], x[2])) if mains else None
        res = max(results, key=lambda x: (x[0], x[2])) if results else None
        floor = P.listing_floor(rec.get("sbd"), rec.get("pymd"), rec.get("first"))
        if rec.get("lst") and not P.listing_ok(rec["lst"], floor):
            rec["lst"] = None
        src = f"{main[2] if main else ''}|{res[2] if res else ''}"
        if rec.get("_dsrc") == src and rec.get("_dv") == DOC_VERSION:
            return
        try:
            if main:
                doc = self.d.document_text(main[2])
                dem = safe(P.demand_dates, doc)
                if dem and (not rec.get("sbd") or dem[1] <= rec["sbd"][0]):
                    rec["dem"] = dem
                rec["lk"] = safe(P.lockup_table, doc) or rec.get("lk")
                rec["lkt"] = safe(P.lockup_timeline, doc) or rec.get("lkt")
                if not res:
                    rec["lst"] = safe(P.listing_date, doc, floor) or rec.get("lst")
            if res:
                doc = self.d.document_text(res[2])
                rec["lst"] = safe(P.listing_date, doc, floor) or rec.get("lst")
                rec["inst"] = safe(P.inst_commit, doc) or rec.get("inst")
        except DartError:
            return  # 다음 실행 때 다시
        rec["_dsrc"], rec["_dv"] = src, DOC_VERSION

    # 6. 지난 3년 공모(IPO) 기업 보호예수 — 상장사 중 증권신고서(지분증권)를 낸 회사 → 증권발행실적보고서로 IPO 확인 → 투자설명서 표
    def backfill_lockups(self) -> None:
        cand = self.lock.setdefault("cand", {})
        win = self.lock.setdefault("win", {})
        cos = self.lock.setdefault("cos", {})
        start = self.today - dt.timedelta(days=LOCK_KEEP_DAYS)
        qs = quarters(start, self.today)
        for name, a, b in qs:
            if win.get(name) == "done":
                continue
            for wa, wb in windows(a, b):
                for cls in ("Y", "K"):
                    for r in self.d.search(wa, wb, pblntf_ty="C", pblntf_detail_ty="C001", corp_cls=cls):
                        n = r.get("corp_name", "")
                        if not P.is_equity_registration(r.get("report_nm", "")) or "스팩" in n or "기업인수목적" in n:
                            continue
                        c = cand.setdefault(r["corp_code"], {"n": n, "first": r["rcept_dt"]})
                        c["first"] = min(c["first"], r["rcept_dt"])
            # 다 지난 분기는 한 번만, 이번 분기(와 막 끝난 분기)는 매일 다시
            win[name] = "done" if (self.today - b).days > 7 else self.today.isoformat()
        def again(r: dict) -> bool:
            st, lv = r.get("_st"), r.get("_lv") or 1
            return st in (None, "wait") or (st == "no" and lv < 2) or (st == "old" and lv < 3)

        todo = [c for c in cand if c not in self.ipo and again(cos.get(c, {}))]
        todo.sort(key=lambda c: cand[c]["first"], reverse=True)  # 최근 공모부터
        done = 0
        for code in todo:
            rec = cos.setdefault(code, {})
            if rec.get("_st") == "wait" and days_since(rec.get("_chk"), self.today) < 7:
                continue
            if self.deadline and time.time() > self.deadline:
                raise TimeUp()
            self.lock_one(code, cand[code], rec)
            done += 1
            if done % 20 == 0:
                self.save_all()
        ipo_n = sum(1 for r in cos.values() if r.get("_st") == "ipo")
        log(f"- 지난 공모 기업 보호예수: 후보 {len(cand):,}곳 중 이번에 {done:,}곳 확인, 공모 기업 {ipo_n:,}곳")

    def lock_one(self, code: str, cand: dict, rec: dict) -> None:
        # 오래된 공시부터 100건 (채권 발행이 잦은 회사도 첫 실적보고서가 빠지지 않게)
        got = self.d.rows("list.json", corp_code=code, bgn_de=cand["first"], pblntf_ty="C", sort="date", sort_mth="asc", page_count=100)
        reps = sorted([r["rcept_dt"], r["report_nm"], r["rcept_no"]] for r in got)
        rec["_chk"] = self.today.isoformat()
        rec["_lv"] = LOCK_VERSION
        regs = [x for x in reps if P.is_equity_registration(x[1])]
        first_reg = regs[0][0] if regs else cand["first"]
        results = [x for x in reps if "증권발행실적보고서" in x[1] and "합병" not in x[1] and x[0] >= first_reg]
        if not results:  # 실적보고서 전이거나 철회 → 일주일 뒤 다시, 넉 달 지나면 그만
            rec["_st"] = "wait" if days_since(f"{first_reg[:4]}-{first_reg[4:6]}-{first_reg[6:8]}", self.today) < 120 else "no"
            return
        # 첫 실적보고서가 유상증자면 공모 아님. 비상장 때 공모(상장일 '해당사항 없음')는 건너뛰고 다음 실적보고서로
        lst = None
        for i, res in enumerate(results[:4]):
            try:
                text = self.d.document_text(res[2])
            except DartError:
                return
            if not safe(P.is_ipo_results, text):
                if i == 0:
                    rec["_st"] = "no"  # 유상증자 등
                    return
                continue
            lst = safe(P.results_listing_date, text, res[0])
            if lst:
                break
        if not lst or days_since(lst, self.today) > LOCK_KEEP_DAYS:
            rec["_st"] = "old"
            return
        rec.update(_st="ipo", n=cand["n"], lst=lst, inst=safe(P.inst_commit, text), res=res[2])
        mains = [x for x in reps if x[0] <= res[0] and (("투자설명서" in x[1] and "일괄" not in x[1]) or P.is_equity_registration(x[1]))]
        if mains:
            main = max(mains, key=lambda x: (x[0], x[2]))
            try:
                doc = self.d.document_text(main[2])
            except DartError:
                return
            rec.update(lk=safe(P.lockup_table, doc), lkt=safe(P.lockup_timeline, doc), main=main[2])
        rec["_dv"] = DOC_VERSION

    # 5. 회사별 상세
    def details(self) -> None:
        codes = self.active()

        def stale(c: str) -> int:
            r = self.cos[c]
            if r.get("_per") != self.fy and (days_since(r.get("_per_try"), self.today) >= 30 or self.can_use_quarter(r)):
                return 0
            if self.company_due(r):
                return 1
            if self.needs_holder_fix(r):
                return 3
            if self.ci and r.get("_crno") and self.ci_due(r):
                return 4  # 업종 이름·상장일 (공공데이터포털만 호출, DART 호출 없음)
            if r.get("_evsig") != self.event_sig(c):
                return 2
            return 9

        todo = sorted((stale(c), c) for c in codes)
        todo = [c for s, c in todo if s < 9]
        done = 0
        for c in todo:
            if self.deadline and time.time() > self.deadline:
                raise TimeUp()
            self.detail_one(c)
            done += 1
            if done % 200 == 0:
                self.save_all()
                log(f"  진행 {done:,}/{len(todo):,} (DART 호출 {self.d.calls:,})")
        log(f"- 회사별 상세: {done:,}곳 갱신")

    def can_use_quarter(self, r: dict) -> bool:
        """사업보고서는 없고 최근 분기·반기 보고서가 있으며, 아직 그걸로 시도하지 않은 회사"""
        per = r.get("_lrp")
        return bool(per) and per[1] != ANNUAL and r.get("_qtry") != per

    def needs_holder_fix(self, r: dict) -> bool:
        return r.get("_per") == self.fy and r.get("_mhv") != HOLDER_VERSION and (not r.get("mhr") or r.get("mh") in ("계", "합계", "소계"))

    def event_sig(self, c: str) -> str:
        return ",".join(sorted(k for k, v in self.events.items() if v[0] == c))

    def company_due(self, r: dict) -> bool:
        """기업개황 다시 받을 때: 넉 달 지남, 받는 항목이 바뀜, 지역이 주소 조각으로 잘못 들어감(해외 주소 등)"""
        bad_reg = bool(r.get("reg")) and r["reg"] not in P.REGION_NAMES
        return days_since(r.get("_co"), self.today) > 120 or r.get("_cov") != COMPANY_VERSION or bad_reg

    def ci_due(self, r: dict) -> bool:
        """기업기본정보(업종명·상장일) 다시 받을 때: 반년 지남, 항목이 바뀜, 상장일이 아직 없음(일주일마다)"""
        age = days_since(r.get("_ind"), self.today)
        return age > 180 or r.get("_civ") != CI_VERSION or (not r.get("lds") and age > 7)

    def detail_one(self, c: str) -> None:
        r = self.cos[c]
        if self.company_due(r):
            info = self.d.get("company.json", corp_code=c)
            if info:
                r.update(
                    ceo=info.get("ceo_nm"),
                    est=info.get("est_dt"),
                    acc=info.get("acc_mt"),
                    reg=P.region(info.get("adres")),
                    ind_code=info.get("induty_code"),
                    _crno=info.get("jurir_no"),
                    **P.contacts(info),
                )
            r["_co"] = self.today.isoformat()
            r["_cov"] = COMPANY_VERSION
        if self.ci and r.get("_crno") and self.ci_due(r):
            try:
                o = self.ci.outline(r["_crno"]) or {}
                r["ind"] = o.get("ind") or r.get("ind")
                # 코스닥 → 코스피 이전상장 후에는 새 시장 날짜만 오므로, 예전에 받은 날짜를 지우지 않고 합침
                r["lds"] = {**(r.get("lds") or {}), **(o.get("lds") or {})} or None
                r["_ind"] = self.today.isoformat()
                r["_civ"] = CI_VERSION
            except CorpInfoError as e:
                log(f"  ⚠️ 업종명 조회 중단: {e}")
                self.ci = None
        if r.get("_per") != self.fy and (days_since(r.get("_per_try"), self.today) >= 30 or self.can_use_quarter(r)):
            self.periodic(c, r)
        if self.needs_holder_fix(r):  # 지분 계산 방식 수정(2026-11-20) → 최대주주 현황만 다시 받기
            rows = self.d.rows("hyslrSttus.json", corp_code=c, bsns_year=self.fy, reprt_code=ANNUAL)
            if rows:
                r.update(P.major_holder(rows))
            r["_mhv"] = HOLDER_VERSION
        sig = self.event_sig(c)
        if r.get("_evsig") != sig:
            self.event_amounts(c)
            r["_evsig"] = sig

    def periodic(self, c: str, r: dict) -> None:
        y = self.fy
        q = dict(corp_code=c, bsns_year=y, reprt_code=ANNUAL)
        holders = self.d.rows("hyslrSttus.json", **q)
        if not holders and self.can_use_quarter(r):  # 사업보고서가 없으면 최근 분기·반기 보고서로
            r["_qtry"] = r["_lrp"]
            q = dict(corp_code=c, bsns_year=r["_lrp"][0], reprt_code=r["_lrp"][1])
            holders = self.d.rows("hyslrSttus.json", **q)
            if holders:
                r["perl"] = P.period_label(r["_lrp"][0], r["_lrp"][1])
        if not holders:  # 그 해 사업보고서가 아직 없음 (신규상장 등) → 30일 뒤 다시
            r["_per_try"] = self.today.isoformat()
            return
        r.update(P.major_holder(holders))
        r["_mhv"] = HOLDER_VERSION
        r["age"] = P.ceo_age(self.d.rows("exctvSttus.json", **q), self.today)
        r.update(P.shares(self.d.rows("stockTotqySttus.json", **q)))
        r.update(P.employees(self.d.rows("empSttus.json", **q)))
        r["bond"] = P.bond_balance(self.d.rows("cprndNrdmpBlce.json", **q))
        r["pay"] = P.payout(self.d.rows("alotMatter.json", **q))
        r.update(P.auditor(self.d.rows("accnutAdtorNmNdAdtOpinion.json", **q)))
        chg = self.d.rows("hyslrChgSttus.json", **q)
        r["chg"] = max(len(chg) - 1, 0) if chg else 0
        cash = None
        for fs in ("CFS", "OFS"):
            cash = P.cash_from_statements(self.d.rows("fnlttSinglAcntAll.json", fs_div=fs, **q))
            if cash is not None:
                break
        r["cash"] = cash
        r["_per"] = y

    EVENT_API = {"CB": "cvbdIsDecsn", "BW": "bdwtIsDecsn", "EB": "exbdIsDecsn", "RI": "piicDecsn", "TQ": "tsstkAqDecsn"}

    def event_amounts(self, c: str) -> None:
        mine = {k: v for k, v in self.events.items() if v[0] == c}
        types = sorted({v[2] for v in mine.values()})
        if not types:
            return
        bgn = min(v[1] for v in mine.values())
        amounts: dict[str, int | None] = {}
        for t in types:
            for row in self.d.rows(f"{self.EVENT_API[t]}.json", corp_code=c, bgn_de=bgn, end_de=self.today.strftime("%Y%m%d")):
                if t in ("CB", "BW", "EB"):
                    v = P.eok(row.get("bd_fta"))
                elif t == "RI":
                    parts = [P.num(row.get(f)) for f in ("fdpp_fclt", "fdpp_bsninh", "fdpp_op", "fdpp_dtrp", "fdpp_ocsa", "fdpp_etc")]
                    s = sum(p for p in parts if p)
                    v = round(s / P.EOK) if s else None
                else:
                    s = (P.num(row.get("aqpln_prc_ostk")) or 0) + (P.num(row.get("aqpln_prc_estk")) or 0)
                    v = round(s / P.EOK) if s else None
                amounts[row.get("rcept_no", "")] = v
        for k, v in mine.items():
            if k in amounts:
                self.events[k] = v[:3] + [amounts[k]]

    # 출력
    # 7. 금융상품 주석
    def annual_reports(self) -> None:
        """사업보고서 접수번호 (주 1회, 시장 전체 목록에서 한 번에 — 회사마다 부르지 않음)"""
        if days_since(self.state.get("ar_scan"), self.today) < 7:
            return
        found: dict[str, list] = {}
        for a, b in windows(self.today - dt.timedelta(days=430), self.today):
            for r in self.d.search(a, b, pblntf_ty="A", pblntf_detail_ty="A001"):
                c = r.get("corp_code")
                v = [r["rcept_dt"], r.get("report_nm", ""), r["rcept_no"]]
                if c in self.cos and "사업보고서" in v[1] and (c not in found or report_key(v) > report_key(found[c])):
                    found[c] = v
        for c, v in found.items():
            self.cos[c]["_ar"] = v
        self.state["ar_scan"] = self.today.isoformat()

    def fin_targets(self) -> list[str]:
        out = []
        for c in self.active():
            r = self.cos[c]
            n = r.get("n") or ""
            if r.get("reg") not in FIN_REGIONS or "스팩" in n or "기업인수목적" in n:
                continue
            if str(r.get("ind_code") or "").startswith(("64", "65", "66")):  # 금융업은 상품 보유가 본업이라 제외
                continue
            out.append(c)
        return out

    @staticmethod
    def fin_reports(r: dict) -> list[list]:
        lr, ar = r.get("lr"), r.get("_ar")
        if lr and ar and report_key(lr) < report_key(ar):
            lr = None  # 예전 기간 보고서의 정정본은 '최근 정기보고서'가 아님
        out = []
        for v in (lr, ar):
            if v and v[2] not in [x[2] for x in out]:
                out.append(v)
        return out

    def fin_due(self, r: dict) -> bool:
        f = r.get("_fin") or {}
        if f.get("err") == self.today.isoformat():
            return False
        return f.get("v") != FIN_VERSION or f.get("m") != FIN_MINOR or set((f.get("res") or {})) != {x[2] for x in self.fin_reports(r)}

    def scan_fin(self) -> None:
        self.annual_reports()
        targets = self.fin_targets()
        todo = [c for c in targets if self.fin_due(self.cos[c])]
        # 아직 지금 규칙으로 읽지 않은 회사(처음·예전 규칙) 먼저, 그다음 새 보고서 — 각각 현금 많은 순
        todo.sort(key=lambda c: ((self.cos[c].get("_fin") or {}).get("v") == FIN_VERSION, (self.cos[c].get("_fin") or {}).get("m") == FIN_MINOR,
                                 -(self.cos[c].get("cash") or 0)))
        done = 0
        for c in todo:
            if self.fin_max is not None and done >= self.fin_max:
                break
            if self.deadline and time.time() > self.deadline:
                raise TimeUp()
            self.fin_one(c)
            done += 1
            if done % 25 == 0:
                self.save_all()
            if done % 200 == 0:
                log(f"  진행 {done:,}/{len(todo):,} (DART 호출 {self.d.calls:,})")
        left = sum(1 for c in targets if self.fin_due(self.cos[c]))
        hit = sum(1 for c in targets if any(x.get("it") for x in self.fin_rows(c)))
        log(f"- 금융상품 주석({'·'.join(FIN_REGIONS)} 상장사 {len(targets):,}곳): 이번에 {done:,}곳 읽음, 남은 {left:,}곳, 보유 기재 {hit:,}곳")

    def fin_one(self, c: str) -> None:
        r = self.cos[c]
        f = r.get("_fin") if (r.get("_fin") or {}).get("v") == FIN_VERSION else None
        f = f or {"v": FIN_VERSION, "res": {}}
        want = self.fin_reports(r)
        res = {k: v for k, v in (f.get("res") or {}).items() if k in {x[2] for x in want}}
        if f.get("m") != FIN_MINOR:
            res = {}  # 작은 규칙 수정: 원문을 다시 읽음 (그동안 화면에는 예전 결과)
            todo_all = True
        else:
            todo_all = False
        for dt_, nm, rc in want:
            if rc in res:
                continue
            try:
                doc = self.d.document_text(rc, main_only=True)
            except DartError:
                f["err"] = self.today.isoformat()  # 오늘은 건너뛰고 다음 실행 때 다시
                break
            res[rc] = {"nm": nm, "base": FN.base_date(nm), **FN.compact(FN.scan(doc))}
        if todo_all and len(res) < len(want):  # 도중에 실패하면 예전 결과를 남겨 둠
            return
        f["res"] = res
        f["m"] = FIN_MINOR
        r["_fin"] = f

    def fin_rows(self, c: str) -> list[dict]:
        """화면용: 보고서별 결과 (최근 기준일 먼저), 나온 것이 있는 보고서만"""
        f = self.cos[c].get("_fin") or {}
        if f.get("v") != FIN_VERSION:  # 예전 규칙으로 읽은 결과는 보여 주지 않음 (다시 읽을 때까지)
            return []
        rows = [{"rc": rc, **v} for rc, v in (f.get("res") or {}).items() if v.get("it") or v.get("mn")]
        return sorted(rows, key=lambda x: (x.get("base") or "", x["rc"]), reverse=True)

    # 8. 적정가치 계산 재료 (사용자 결정 2026-12-17: 개인 계산기용 공시 숫자, 의견 없음) — 하루 VAL_DAILY건까지, 새 보고서가 나올 때만 다시
    def val_targets(self) -> list[str]:
        return [c for c in self.active() if not re.search(r"스팩|기업인수목적", self.cos[c].get("n") or "")]

    def val_akey(self, r: dict) -> str:
        ar = r.get("_ar")
        return f"{self.fy}|{ar[2] if ar else ''}"

    def val_qrep(self, r: dict) -> list | None:
        """사업보고서보다 최근인 분·반기 보고서 (없으면 None)"""
        lr, per, ar = r.get("lr"), r.get("_lrp"), r.get("_ar")
        if not lr or not per or per[1] == ANNUAL or (ar and report_key(lr) <= report_key(ar)):
            return None
        return lr

    def val_due(self, c: str) -> bool:
        r, v = self.cos[c], self.val.get(c) or {}
        if v.get("err") == self.today.isoformat():
            return False
        if v.get("v") != VAL.VAL_VERSION or v.get("m") != VAL.VAL_MINOR or v.get("akey") != self.val_akey(r) or (v.get("fs") and v.get("old") != self.fy):
            return True
        ar = r.get("_ar")
        if ar and (v.get("biz_rc") != ar[2] or v.get("biz_v") != BZ.BIZ_VERSION):  # 하는 일(사업의 개요) 아직 안 읽음
            return True
        q = self.val_qrep(r)
        return (q[2] if q else None) != v.get("q_rc") or (r.get("lr") or [None, None, None])[2] != v.get("sh_rc")

    def scan_val(self) -> None:
        if self.state.get("val_day") != self.today.isoformat():
            self.state.update(val_day=self.today.isoformat(), val_used=0)
        targets = self.val_targets()
        if self.val_debug:  # 점검: 지정한 회사만 처음부터 다시
            todo = [c for c in targets if self.cos[c].get("s") in self.val_debug]
            for c in todo:
                self.val.pop(c, None)
            for c in todo:
                self.val_one(c)
            return
        todo = [c for c in targets if self.val_due(c)]
        # 처음 받는 회사 → 새 보고서 → 작은 규칙 수정으로 다시 받는 회사, 각각 시총 큰 순
        todo.sort(key=lambda c: (bool((self.val.get(c) or {}).get("years")), (self.val.get(c) or {}).get("m") != VAL.VAL_MINOR, -(self.cos[c].get("cap") or 0)))
        done = 0
        for c in todo:
            if self.state["val_used"] >= VAL_DAILY or (self.val_max is not None and done >= self.val_max):
                break
            if self.deadline and time.time() > self.deadline:
                raise TimeUp()
            before = self.d.calls
            try:
                self.val_one(c)
            finally:
                self.state["val_used"] += self.d.calls - before
            done += 1
            if done % 25 == 0:
                self.save_all()
        vs = [self.val.get(c) or {} for c in targets]
        cnt = lambda f: sum(1 for v in vs if f(v))
        last = lambda v: (v.get("years") or {}).get(max(v.get("years") or {"0": 0}))
        log(f"- 적정가치 계산 재료: 이번에 {done:,}곳 (오늘 DART {self.state['val_used']:,}회), 남은 {sum(1 for c in targets if self.val_due(c)):,}곳 / "
            f"연도별 재무 {cnt(lambda v: v.get('years')):,}곳 · 지배주주순이익 {cnt(lambda v: (last(v) or {}).get('ni_k') == '지배주주순이익'):,} · "
            f"감가상각비 {cnt(lambda v: (last(v) or {}).get('da') is not None):,} · 최근 4분기 {cnt(lambda v: v.get('ttm')):,} · 주식 수 {cnt(lambda v: v.get('sh')):,}")

    def val_base(self, r: dict, rc: str | None, year: int) -> str | None:
        """사업보고서 기준일: 보고서 이름 '(2025.12)'에서, 없으면 결산월로"""
        import calendar

        ar = r.get("_ar")
        if ar and ar[2] == rc and FN.base_date(ar[1]):
            return FN.base_date(ar[1])
        mo = int(r.get("acc") or 12) if str(r.get("acc") or "").isdigit() else 12
        return f"{year:04d}-{mo:02d}-{calendar.monthrange(year, mo)[1]:02d}" if 1 <= mo <= 12 else None

    def val_years(self, rows: list[dict], year: int, fs: str, r: dict, keep: tuple = ()) -> dict:
        cons = fs == "CFS"
        rc = next((x.get("rcept_no") for x in rows if x.get("rcept_no")), None)
        base0 = self.val_base(r, rc, year)
        out = {}
        for col, yy, lab in (("thstrm_amount", year, "당기"), ("frmtrm_amount", year - 1, "전기"), ("bfefrmtrm_amount", year - 2, "전전기")):
            if keep and yy not in keep:
                continue
            b = VAL.balance(rows, col, cons)
            ni, nik = VAL.net_income(rows, col, cons)
            if b.get("eq") is None and ni is None:
                continue
            rec = {"base": f"{int(base0[:4]) - (year - yy):04d}{base0[4:]}" if base0 else None, "rc": rc,
                   "rp": f"{year} 사업보고서 ({lab})", **b, "ni": ni, "ni_k": nik, **VAL.depreciation(rows, col)}
            if rec.get("da") is not None:
                rec["da_src"] = "현금흐름표"
            if yy != year:  # 세부 항목은 그 보고서의 당기만
                rec.pop("debt_items", None)
                rec.pop("da_items", None)
                rec.pop("stfa_items", None)
            out[str(yy)] = rec
        return out

    def val_doc(self, c: str, r: dict, v: dict, da_needed: bool) -> None:
        """최근 사업보고서 원문(본문)을 한 번 읽어: 현금흐름표에 없던 감가상각비(주석) + 하는 일(사업의 개요·주요 제품)"""
        ar = r.get("_ar")
        if not ar:
            return
        dbg = r.get("s") in self.val_debug
        y0, y1 = (v.get("years") or {}).get(str(self.fy)), (v.get("years") or {}).get(str(self.fy - 1))
        need_da = bool(da_needed and y0 and (y0.get("da") is None or dbg))
        need_biz = v.get("biz_rc") != ar[2] or v.get("biz_v") != BZ.BIZ_VERSION or dbg
        if not (need_da or need_biz):
            return
        doc = self.d.document_text(ar[2], main_only=True)
        if need_da:
            nd = VAL.da_from_notes(doc, v.get("fs") == "CFS")
            if dbg:
                log(f"  [점검] {r.get('s')} 주석 감가상각비: 본문 {y0.get('da')} / 주석 {nd}")
            if nd and y0.get("da") is None:
                y0.update(da=nd["cur"], da_amort=nd["amort"], da_items=nd["items"], da_src=nd["src"], da_rc=ar[2])
                if y1 and y1.get("da") is None and nd["prior"] is not None:
                    y1.update(da=nd["prior"], da_amort=nd["amort"], da_src=nd["src"] + " 전기", da_rc=ar[2])
        if need_biz:
            b = BZ.business(doc) if doc else None
            if dbg:
                log(f"  [점검] {r.get('s')} 하는 일: {b}")
            v["biz"] = b
            v.update(biz_rc=ar[2], biz_rp=ar[1], biz_v=BZ.BIZ_VERSION)

    def val_fs_rows(self, c: str, year, code: str, fs: str | None) -> tuple[str | None, list]:
        for f in ([fs] if fs else ["CFS", "OFS"]):
            rows = self.d.rows("fnlttSinglAcntAll.json", corp_code=c, bsns_year=year, reprt_code=code, fs_div=f)
            if rows and self.cos[c].get("s") in self.val_debug:
                log(f"  [점검] {self.cos[c].get('s')} {year} {code} {f}: " + " | ".join(
                    f"{x.get('sj_div')}{x.get('ord')}:{(x.get('account_id') or '')[-28:]}:{x.get('account_nm')}" for x in rows
                    if (x.get("sj_div") == "BS" and re.search(r"지배|자본총계|부채총계|자산총계|공사", x.get("account_nm") or ""))
                    or (x.get("sj_div") in ("IS", "CIS") and re.search(r"지배|귀속|순이익|순손실|순손익|소유주", x.get("account_nm") or ""))))
            if rows:
                return f, rows
        return fs, []

    def val_one(self, c: str) -> None:
        import copy

        r = self.cos[c]
        old = self.val.get(c) if (self.val.get(c) or {}).get("v") == VAL.VAL_VERSION else None
        v = copy.deepcopy(old) if old else {"v": VAL.VAL_VERSION}
        if v.get("m") != VAL.VAL_MINOR:  # 규칙이 조금 바뀜: 처음부터 다시 받음 (끝까지 받기 전에는 예전 값 유지)
            for k in ("akey", "old", "q_rc", "sh_rc"):
                v.pop(k, None)
        da_needed = False
        try:
            akey = self.val_akey(r)
            if v.get("akey") != akey:  # 새 사업보고서(또는 정정): 당기·전기·전전기
                fs, rows = self.val_fs_rows(c, self.fy, ANNUAL, None)
                v.update(akey=akey, fs=fs if rows else None, old=None, years={})
                if rows:
                    v["years"] = self.val_years(rows, self.fy, fs, r)
                    da_needed = True
                    arows = self.d.rows("alotMatter.json", corp_code=c, bsns_year=self.fy, reprt_code=ANNUAL)
                    if r.get("s") in self.val_debug:
                        log(f"  [점검] {r.get('s')} 배당: " + " | ".join(f"{x.get('se')}:{x.get('stock_knd')}:{x.get('thstrm')}" for x in arows))
                    dv = VAL.dividends(arows, self.fy)
                    for y, d in dv.items():
                        if str(y) in v["years"]:
                            v["years"][str(y)]["dps"] = d
            if v.get("fs") and v.get("old") != self.fy:  # 3년 전 사업보고서: 그 전 두 해 (같은 연결/개별 기준만)
                y3 = self.fy - 3
                _, rows = self.val_fs_rows(c, y3, ANNUAL, v["fs"])
                for k, rec in self.val_years(rows, y3, v["fs"], r, keep=(y3, y3 - 1)).items() if rows else []:
                    v["years"].setdefault(k, rec)
                v["old"] = self.fy
            q = self.val_qrep(r)
            if (q[2] if q else None) != v.get("q_rc"):
                v["q"], v["ttm"], v["q_rc"] = None, None, None
                if q:
                    fs, rows = self.val_fs_rows(c, r["_lrp"][0], r["_lrp"][1], v.get("fs"))
                    if rows:
                        cons = fs == "CFS"
                        cum, cum_prev, nik = VAL.net_income_cum(rows, cons)
                        base = FN.base_date(q[1])
                        v["q"] = {"base": base, "rc": q[2], "rp": q[1], "fs": fs, **VAL.balance(rows, "thstrm_amount", cons), "ni_cum": cum, "ni_cum_prev": cum_prev, "ni_k": nik}
                        ys = v.get("years") or {}
                        ya = max(ys) if ys else None
                        a = ys.get(ya) if ya else None
                        months = (int(base[:4]) * 12 + int(base[5:7])) - (int(a["base"][:4]) * 12 + int(a["base"][5:7])) if a and a.get("base") and base else None
                        if a and months and 0 < months < 12 and fs == v.get("fs") and nik == a.get("ni_k") and None not in (a.get("ni"), cum, cum_prev):
                            v["ttm"] = {"ni": round(a["ni"] + cum - cum_prev, 1), "base": base, "rc": q[2], "rp": q[1], "ni_k": nik,
                                        "how": f"{ya} 사업연도 + {q[1]} 누적 − 전년 같은 기간 누적"}
                    v["q_rc"] = q[2]
            lr, per = r.get("lr"), r.get("_lrp")
            if lr and per and lr[2] != v.get("sh_rc"):
                srows = self.d.rows("stockTotqySttus.json", corp_code=c, bsns_year=per[0], reprt_code=per[1])
                if r.get("s") in self.val_debug:
                    log(f"  [점검] {r.get('s')} 주식총수 {per}: " + " | ".join(f"{x.get('se')}:{x.get('istc_totqy')}:{x.get('tesstk_co')}" for x in srows))
                sh = VAL.share_counts(srows)
                src = lr
                if not sh.get("common") and per[1] != ANNUAL and r.get("_ar"):  # 분·반기 보고서엔 이 표가 비어 있을 때가 많음 → 최근 사업보고서
                    sh = VAL.share_counts(self.d.rows("stockTotqySttus.json", corp_code=c, bsns_year=self.fy, reprt_code=ANNUAL))
                    src = r["_ar"]
                v["sh"] = {**sh, "rc": src[2], "rp": src[1]} if sh.get("common") else None
                v["sh_rc"] = lr[2]
            self.val_doc(c, r, v, da_needed)
            v.pop("err", None)
            v["m"] = VAL.VAL_MINOR
            self.val[c] = v
        except DartError:  # 도중에 실패하면 받던 것은 버리고 예전 값을 둔 채 다음 실행 때 다시
            keep = old or {"v": VAL.VAL_VERSION}
            keep["err"] = self.today.isoformat()
            self.val[c] = keep

    def val_output(self) -> dict:
        out: dict = {"_meta": {
            "updated": self.today.isoformat(), "source": "OpenDART 정기보고서 (단일회사 전체 재무제표·주식의 총수 현황·배당에 관한 사항)",
            "unit": "금액 억원(소수 1자리), 주식 수 주, 주당배당금 원",
            "null": "공시에서 해당 계정을 찾지 못했거나(표준계정·이름 규칙), 아직 받지 않음",
            "fields": {
                "fs": "CFS 연결 / OFS 개별 (연결이 있으면 연결)", "years": "사업연도별 (최근 5개 연도까지)", "base": "기준일", "rc": "접수번호 (원문: https://dart.fss.or.kr/dsaf001/main.do?rcpNo=접수번호)",
                "rp": "숫자를 읽은 보고서 (전기·전전기 값은 그 보고서의 비교 표시 금액)",
                "eq": "지배기업 소유주지분 (eq_k가 '자본총계'면 개별 재무제표 또는 지배·비지배 구분 없는 연결의 자본총계)",
                "ni": "지배기업 소유주 귀속 당기순이익 (연결인데 비지배지분이 없으면 당기순이익과 같아 지배주주순이익으로 봄. ni_k가 '당기순이익'이면 개별 재무제표, 또는 비지배지분이 있는데 귀속 구분이 없는 연결)",
                "da": "감가상각비(+상각비) 합. da_src='현금흐름표'면 현금흐름표 본문, 아니면 사업보고서 주석(「영업활동에서 창출된 현금」 조정 표, 없으면 「비용의 성격별 분류」 표, da_rc 접수번호). da_amort=true면 무형자산상각비 포함. 둘 다 없으면 null",
                "debt": "재무상태표 부채 중 차입금·사채 합 (리스부채 제외, debt_items에 계정별). 해당 계정이 없으면 0. 차입금이 '금융부채'에 합쳐 표시된 회사는 null이고 debt_fl에 금융부채 합(기타·파생·리스 제외, 차입금 외 항목이 섞일 수 있음)",
                "lease": "리스부채", "cash": "현금및현금성자산", "stfi": "단기금융상품 (계정이 따로 없으면 null)",
                "stfa": "현금성자산 외 단기 금융자산 합: 유동자산 중 단기금융상품·단기금융자산·단기투자증권·상각후원가·공정가치 금융자산·예금 등 (기타·대여·채권·파생 제외, stfa_items에 계정별). 유동·비유동 구분이 없는 재무상태표(금융회사 등)는 null",
                "dps": "보통주 주당 현금배당금(원), 0은 배당 없음('-')",
                "q": "사업보고서 이후 최근 분·반기 보고서의 재무상태(기준일 시점)와 지배주주순이익 누적(ni_cum, 전년 같은 기간 ni_cum_prev)",
                "ttm": "최근 4개 분기 지배주주순이익 = 최근 사업연도 + 분·반기 누적 − 전년 같은 기간 누적 (같은 기준일 때만)",
                "sh": "최근 정기보고서 주식의 총수(분·반기 보고서에 표가 비어 있으면 최근 사업보고서): common 보통주(의결권 있는 주식) 발행주식 총수, treasury 자기주식, float 유통주식, pref 보통주 외(우선주·종류주식 등) 발행 총수, base 기준일",
            }}}
        for c in self.val_targets():
            v = self.val.get(c) or {}
            if v.get("v") != VAL.VAL_VERSION or not (v.get("years") or v.get("q") or v.get("sh")):
                continue
            r = self.cos[c]
            years = [{"y": int(k), **{kk: vv for kk, vv in rec.items() if vv is not None}} for k, rec in sorted((v.get("years") or {}).items(), reverse=True)][:5]
            out[c] = {k: x for k, x in {"n": r.get("n"), "s": r.get("s"), "fs": v.get("fs"), "years": years, "q": v.get("q"), "ttm": v.get("ttm"), "sh": v.get("sh")}.items() if x}
        return out

    def save_all(self) -> None:
        save("state.json", self.state)
        save("companies.json", self.cos)
        save("events.json", self.events)
        save("ipo_state.json", self.ipo)
        save("lockup_state.json", self.lock)
        save("val_state.json", self.val)

    def outputs(self) -> None:
        y1 = (self.today - dt.timedelta(days=365)).strftime("%Y%m%d")
        by_c: dict[str, list] = {}
        for k, v in self.events.items():
            by_c.setdefault(v[0], []).append([v[1], v[2], k, v[3] if len(v) > 3 else None])
        # 상장일: 기업기본정보가 우선, 없으면 공모 탭·지난 공모(보호예수) 자료의 상장일
        ipo_lst = {c: r.get("lst") for c, r in self.lock.get("cos", {}).items() if r.get("_st") == "ipo" and r.get("lst")}
        ipo_lst.update({c: r["lst"] for c, r in self.ipo.items() if r.get("listed") and r.get("lst")})
        rows = []
        fin_out: dict[str, list] = {}
        for c in self.active():
            r = self.cos[c]
            ev = sorted(by_c.get(c, []), reverse=True)
            agg = {}
            for t in ("MZ", "RI", "TQ"):
                pick = [e for e in ev if (e[1] in ("CB", "BW", "EB") if t == "MZ" else e[1] == t) and (t != "TQ" or e[0] >= y1)]
                amts = [e[3] for e in pick if e[3] is not None]
                agg[t] = [len(pick), sum(amts) if amts else None, pick[0][0] if pick else None] if pick else None
            out = {k: v for k, v in r.items() if not k.startswith("_") and v is not None}
            out["c"] = c
            out["mz"], out["ri"], out["tq"] = agg["MZ"], agg["RI"], agg["TQ"]
            out["evl"] = ev[:12]
            out["ind"] = r.get("ind") or (f"업종코드 {r['ind_code']}" if r.get("ind_code") else None)
            lds = {k: v for k, v in (r.get("lds") or {}).items() if k in ("Y", "K")}
            out["ld"] = P.first_listing(r.get("lds")) or ipo_lst.get(c)
            out["lds"] = lds if len(lds) > 1 else None  # 코스닥 → 코스피 이전상장처럼 두 시장 날짜가 있을 때만
            if (r.get("_fin") or {}).get("v") == FIN_VERSION and (r.get("_fin") or {}).get("res"):
                out["fs"] = 1  # 금융상품 주석을 읽은 회사 (화면에서 '찾지 못함'과 '아직 안 읽음' 구분)
            fr = self.fin_rows(c)
            if fr:
                fin_out[c] = fr
                fk: dict[str, list] = {}
                for k in FN.ORDER:  # 종류마다 그 종류가 나온 가장 최근 보고서의 당기(말) 금액과 기준일
                    x = next((x for x in fr if k in x.get("it", {})), None)
                    if x and x["it"][k].get("cur"):
                        fk[k] = [x["it"][k]["cur"], x.get("base")]
                out["fk"] = fk or None
                out["fm"] = sorted({k for x in fr for k in x.get("mn", {})} - set(fk)) or None  # 본문에만 언급(금액 없음)
            rows.append({k: v for k, v in out.items() if v not in (None, [], "")})
        rows.sort(key=lambda x: x.get("n", ""))
        save("listed.json", rows)
        save("fin.json", fin_out)
        save("val.json", self.val_output())
        save("biz.json", {c: {k: x for k, x in {**(v.get("biz") or {}), "rc": v.get("biz_rc"), "rp": v.get("biz_rp")}.items() if x}
                          for c, v in self.val.items() if v.get("biz_rc") and c in self.cos and not self.cos[c].get("_gone")})

        ipo_rows = []
        for c, r in self.ipo.items():
            names = [x[1] for x in r.get("reports", [])]
            if names and not any(P.is_equity_registration(n) for n in names):
                continue
            floor = P.listing_floor(r.get("sbd"), r.get("pymd"), r.get("first"))
            lst = r.get("lst") if P.listing_ok(r.get("lst"), floor) else None
            stage = P.ipo_stage(self.today, names, bool(r.get("listed")), r.get("sbd") or [], lst)
            last = max(r.get("reports") or [["", "", ""]], key=lambda x: x[0])
            ipo_rows.append({
                "c": c, "n": r.get("n"), "stage": stage, "first": r.get("first"), "sbd": r.get("sbd"),
                "pymd": r.get("pymd"), "price": r.get("price"), "total": r.get("total"), "lead": r.get("lead"),
                "ceo": r.get("ceo"), "s": r.get("stock"), "spac": ("스팩" in (r.get("n") or "")) or ("기업인수목적" in (r.get("n") or "")),
                "lst": lst, "hm": r.get("hm"), "ir": r.get("ir"), "tel": r.get("tel"), "rc": last[2], "reports": sorted(r.get("reports") or [], reverse=True)[:8],
                "dem": r.get("dem"), "lk": P.tidy_lockup(r.get("lk")), "lkt": r.get("lkt"), "inst": r.get("inst"), "rel": release_events(r, lst),
            })
        ipo_rows.sort(key=lambda x: (x.get("sbd") or ["9999"])[0])
        save("ipo.json", ipo_rows)

        # 보호예수 탭: 추적 중인 공모 기업 + 지난 3년 공모 기업, 해제 예정일이 한 달 전 이후인 것
        since = (self.today - dt.timedelta(days=31)).isoformat()
        lock_rows = []
        sources = [(c, r, "ipo") for c, r in self.ipo.items() if r.get("listed")]
        sources += [(c, r, "past") for c, r in self.lock.get("cos", {}).items() if r.get("_st") == "ipo" and c not in self.ipo]
        for c, r, src in sources:
            floor = P.listing_floor(r.get("sbd"), r.get("pymd"), r.get("first"))
            lst = r.get("lst") if src == "past" or P.listing_ok(r.get("lst"), floor) else None
            rel = [x for x in release_events(r, lst) or [] if x[0] >= since]
            if not rel:
                continue
            co = self.cos.get(c, {})
            lkt = r.get("lkt") or []
            lock_rows.append({
                "c": c, "n": co.get("n") or r.get("n"), "s": co.get("s") or r.get("stock"), "m": co.get("m"), "cap": co.get("cap"),
                "ceo": co.get("ceo") or r.get("ceo"), "lst": lst, "rel": rel, "lk": P.tidy_lockup(r.get("lk")), "inst": r.get("inst"),
                "d0": lkt[0] if lkt else None, "rc": r.get("main") or (r.get("_dsrc") or "").split("|")[0] or None, "src": src,
            })
        lock_rows.sort(key=lambda x: x["rel"][0][0])
        save("lockups.json", lock_rows)

        fin_t = self.fin_targets()
        total = len(self.active())
        done = sum(1 for c in self.active() if self.cos[c].get("_per") == self.fy)
        save("meta.json", {
            "updated": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"),
            "cap_date": self.state.get("cap_date"), "cap_source": CAP_SOURCE,
            "fy": self.fy, "listed": total, "detail_done": done, "ipo": len(ipo_rows), "dart_calls": self.d.calls,
            "lock_cos": len(lock_rows), "lock_cand": len(self.lock.get("cand", {})),
            "fin_regions": list(FIN_REGIONS), "fin_target": len(fin_t), "fin_hit": sum(1 for c in fin_t if c in fin_out),
            "fin_left": sum(1 for c in fin_t if self.fin_due(self.cos[c])),
            "lock_left": sum(1 for c in self.lock.get("cand", {}) if c not in self.ipo and self.lock.get("cos", {}).get(c, {}).get("_st") in (None, "wait")),
        })


def main() -> int:
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        print("DART_API_KEY 비밀값이 없습니다")
        return 1
    budget = int(os.environ.get("DART_DAILY_BUDGET", "11000"))
    gokr = os.environ.get("DATA_GO_KR_KEY", "").strip()
    today = dt.date.today()
    b = Builder(Dart(key, budget), CorpInfo(gokr) if gokr else None, today)
    t0 = time.time()
    b.deadline = t0 + int(os.environ.get("MAX_MINUTES", "230")) * 60
    b.mc = MarketCap(gokr) if gokr else None
    fm = os.environ.get("FIN_MAX", "").strip()
    b.fin_max = int(fm) if fm.isdigit() else None
    vm = os.environ.get("VAL_MAX", "").strip()
    b.val_max = int(vm) if vm.isdigit() else None
    b.val_debug = {x.strip() for x in os.environ.get("VAL_DEBUG", "").split(",") if x.strip()}
    steps = [b.universe, b.market_caps, b.financials, b.scan_events, b.scan_ipo, b.details, b.backfill_lockups, b.scan_fin, b.scan_val]
    for step in steps:
        try:
            step()
        except BudgetExceeded:
            log(f"- 오늘 호출 예산({budget:,}회)을 다 써서 여기까지 하고 다음 실행 때 이어서 합니다")
            break
        except TimeUp:
            log("- 실행 시간이 길어져 여기까지 저장하고 다음 실행 때 이어서 합니다")
            break
        except DartError as e:
            log(f"- ⚠️ {step.__name__} 중 오류: {e} (다음 단계로 넘어감)")
        except Exception as e:  # 한 출처가 이상해도 나머지 수집·저장·배포는 계속 (2026-12-14~16 시총 접속 끊김으로 전체가 멈췄던 일)
            log(f"- ⚠️ {step.__name__} 중 예상 못 한 오류: {type(e).__name__} {safe_msg(e)} (다음 단계로 넘어감)")
        finally:
            b.save_all()
    b.outputs()
    log(f"- DART 호출 {b.d.calls:,}회, {int(time.time() - t0)}초")
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("# 법인 DB 갱신\n\n" + "\n".join(log_lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
