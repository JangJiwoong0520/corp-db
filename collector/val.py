"""적정가치 계산 재료: 공시 숫자만 (사용자 결정 2026-12-17 — 계산은 사용자 기기의 개인 계산기에서, corp-db에는 의견 없이 사실만).

출처: OpenDART 개발가이드 (2026-12-17 확인)
- 단일회사 전체 재무제표 fnlttSinglAcntAll.json — corp_code, bsns_year, reprt_code(11011 사업·11012 반기·11013 1분기·11014 3분기), fs_div(CFS 연결·OFS 개별)
  응답 rcept_no, sj_div(BS·IS·CIS·CF·SCE), account_id(XBRL 표준계정ID), account_nm, ord
  금액 thstrm_amount(당기)·frmtrm_amount(전기)·bfefrmtrm_amount(전전기, 사업보고서만)
  분·반기 손익: thstrm_amount = 3개월, thstrm_add_amount = 당기 누적, frmtrm_add_amount = 전기 누적
- 주식의 총수 현황 stockTotqySttus.json — se(보통주·우선주·합계), istc_totqy(발행주식의 총수), tesstk_co(자기주식수), distb_stock_co(유통주식수), stlm_dt
- 배당에 관한 사항 alotMatter.json — se(구분), stock_knd(보통주 등), thstrm·frmtrm·lwfr(당기·전기·전전기), stlm_dt

규칙 기반만 (외부 AI 없음). 표준계정ID가 있으면 그것으로, 없으면 계정 이름으로 찾는다. 못 찾으면 None.
"""

from __future__ import annotations

import re

from parse import EOK, norm, num

VAL_MINOR = 3  # 작은 규칙 수정 — 올리면 다시 받되, 다시 받기 전까지 예전 값을 그대로 둠 (1: 배당 종류 칸·종류주식·순이익 이름·공사채무, 2: 단기 금융자산 stfa·주석 감가상각비, 3: 비금융자산·전기 표·칸 검증, 2026-12-28)
VAL_VERSION = 3  # 2: 비유동부채 차입금·금융부채 합산 표시·주식 수 사업보고서 대체, 3: 비금융부채 제외 (2026-12-17 실제 공시 점검)


def eok1(v) -> float | None:
    """원 → 억원 (소수 1자리)"""
    x = num(v)
    return None if x is None else round(x / EOK, 1)


def _nm(r: dict) -> str:
    return norm(r.get("account_nm", "")).replace("(", "").replace(")", "")


def _id(r: dict) -> str:
    return (r.get("account_id") or "").strip()


def _sj(rows: list[dict], *kinds: str) -> list[dict]:
    out = [r for r in rows if r.get("sj_div") in kinds]
    return sorted(out, key=lambda r: int(r.get("ord") or 0) if str(r.get("ord") or "").isdigit() else 0)


# ── 재무상태표 ──
ID_EQ_PARENT = {"ifrs-full_EquityAttributableToOwnersOfParent"}
ID_EQ = {"ifrs-full_Equity"}
ID_CASH = {"ifrs-full_CashAndCashEquivalents"}
ID_ASSETS = {"ifrs-full_Assets"}
ID_LIAB = {"ifrs-full_Liabilities"}
PARENT_RX = re.compile(r"^지배(기업|회사|주주)")
DEBT_RX = re.compile(r"차입금|사채|유동성장기부채|차입부채")
DEBT_NOT = re.compile(r"이자|할인|할증|조정|충당|보증|미지급|선급|파생|평가|대여|채권|채무|공사|자산|리스|상환권|전환권|신주인수권(?!부사채)|비지배")  # 공사·채무: '초과청구공사채무'(2026-12-28 실제)
LEASE_RX = re.compile(r"리스부채")
LUMP_RX = re.compile(r"금융부채")  # 차입금·사채를 '단기금융부채'·'비유동금융부채'로 합쳐 표시하는 회사 (2026-12-17 실제 확인)
LUMP_NOT = re.compile(r"비금융|기타|파생|리스|공정가치")
# 자산 부분이 끝나는 행: DART 순서는 자산총계 → 자산 항목 → 자본총계 → … → 유동부채 항목 → 부채총계 → 비유동부채 항목 (2026-12-17 실제 확인)
ID_SECTION_END = {"ifrs-full_Equity", "ifrs-full_Liabilities", "ifrs-full_CurrentLiabilities", "ifrs-full_NoncurrentLiabilities", "ifrs-full_EquityAndLiabilities"}
SECTION_END_RX = re.compile(r"^(자본총계|부채총계|유동부채|비유동부채|부채와자본총계|자본과부채총계|부채및자본총계|자본및부채총계)$")


def _liab_rows(bs: list[dict]) -> list[dict]:
    """자산 부분(자산총계 ~ 다음 합계 행 전)을 뺀 나머지 행 — 부채 항목은 부채총계 앞뒤(유동·비유동)에 있음"""
    a = next((i for i, r in enumerate(bs) if _id(r) in ID_ASSETS or _nm(r) == "자산총계"), None)
    if a is None:
        return [r for r in bs if "자산" not in _nm(r)]
    end = next((i for i in range(a + 1, len(bs)) if _id(bs[i]) in ID_SECTION_END or SECTION_END_RX.search(_nm(bs[i]))), len(bs))
    return bs[:a] + bs[end:]


# 단기 금융자산 (현금성자산 제외): 유동자산 부분의 단기금융상품·단기금융자산·단기투자증권·상각후원가·공정가치 금융자산 등 (2026-12-28 사용자 요청)
STFA_RX = re.compile(r"금융(자산|상품)|투자(자산|증권)|매매증권|상각후원가|공정가치|예금|매도가능|만기보유")
STFA_NOT = re.compile(r"현금|비금융|파생|대여|채권|미수|선급|보증|리스|매출|기타|담보|제한|위험회피|장기|비유동|합계")  # 비금융: '유동비금융자산'(2026-12-28 실제)
ID_CUR_ASSETS = {"ifrs-full_CurrentAssets"}
ID_NONCUR_ASSETS = {"ifrs-full_NoncurrentAssets"}


def _current_assets(bs: list[dict]) -> list[dict]:
    """유동자산 행 ~ 비유동자산 행 사이 (유동·비유동 구분이 없는 재무상태표면 빈 목록)"""
    a = next((i for i, r in enumerate(bs) if _id(r) in ID_CUR_ASSETS or _nm(r) == "유동자산"), None)
    if a is None:
        return []
    b = next((i for i in range(a + 1, len(bs)) if _id(bs[i]) in ID_NONCUR_ASSETS or _nm(bs[i]) == "비유동자산"
              or _id(bs[i]) in ID_SECTION_END or SECTION_END_RX.search(_nm(bs[i]))), len(bs))
    return bs[a + 1 : b]


def _drop_subtotals(items: list[list]) -> list[list]:
    """'차입금' 같은 소계 행이 구성 행과 함께 있으면 (나머지 합과 같으면) 뺌"""
    if len(items) < 3:
        return items
    total = sum(v for _, v in items)
    return [x for x in items if abs(x[1] - (total - x[1])) > max(0.011 * abs(x[1]), 0.15)]


def balance(rows: list[dict], col: str, consolidated: bool) -> dict:
    """재무상태표 한 시점: eq(지배주주지분, 개별이면 자본총계), cash, stfi(단기금융상품), debt(차입금·사채 합), lease(리스부채), debt_items"""
    bs = _sj(rows, "BS")
    if not bs:
        return {}
    val = lambda r: eok1(r.get(col))
    out: dict = {}
    eq = None
    if consolidated:
        r = next((r for r in bs if _id(r) in ID_EQ_PARENT), None) or next((r for r in bs if PARENT_RX.search(_nm(r)) and re.search(r"지분|자본", _nm(r))), None)
        eq = val(r) if r else None
        out["eq_k"] = "지배주주지분" if eq is not None else None
    if eq is None:  # 개별 재무제표, 또는 연결인데 지배·비지배 구분이 없는 회사
        r = next((r for r in bs if _id(r) in ID_EQ), None) or next((r for r in bs if _nm(r) == "자본총계"), None)
        eq = val(r) if r else None
        out["eq_k"] = "자본총계" if eq is not None else None
    out["eq"] = eq
    r = next((r for r in bs if _id(r) in ID_CASH), None) or next((r for r in bs if _nm(r) == "현금및현금성자산"), None)
    out["cash"] = val(r) if r else None
    st = [val(r) for r in bs if _nm(r) == "단기금융상품" and val(r) is not None]
    out["stfi"] = round(sum(st), 1) if st else None
    fa = [[r.get("account_nm", "").strip(), val(r)] for r in _current_assets(bs) if STFA_RX.search(_nm(r)) and not STFA_NOT.search(_nm(r)) and (val(r) or 0) > 0]
    out["stfa"] = round(sum(v for _, v in fa), 1) if fa else (0.0 if _current_assets(bs) else None)
    out["stfa_items"] = fa
    items, lease, lump = [], [], []
    for r in _liab_rows(bs):
        n, v = _nm(r), val(r)
        if v is None or v <= 0:
            continue
        if LEASE_RX.search(n):
            lease.append(v)
        elif DEBT_RX.search(n) and not DEBT_NOT.search(n):
            items.append([r.get("account_nm", "").strip(), v])
        elif LUMP_RX.search(n) and not LUMP_NOT.search(n):
            lump.append([r.get("account_nm", "").strip(), v])
    items = _drop_subtotals(items)
    if items:
        out["debt"] = round(sum(v for _, v in items), 1)
    elif lump:  # 차입금이 '금융부채'에 합쳐져 따로 알 수 없음 → debt는 비우고 금융부채 합을 따로
        out["debt"] = None
        out["debt_fl"] = round(sum(v for _, v in lump), 1)
        items = lump
    else:
        out["debt"] = 0.0
    out["debt_items"] = items
    out["lease"] = round(sum(lease), 1) if lease else None
    return out


# ── 손익계산서 ──
ID_NI_PARENT = {"ifrs-full_ProfitLossAttributableToOwnersOfParent"}
ID_NI = {"ifrs-full_ProfitLoss"}
NI_NAME_RX = re.compile(r"^(당기|분기|반기)?순(이익|손실|손익)")


PARENT_NI_NOT = re.compile(r"포괄|주당|계속|중단")


def _has_nci(rows: list[dict]) -> bool:
    """재무상태표에 비지배지분 금액이 있나 (없으면 연결 당기순이익 = 지배주주순이익)"""
    return any(_id(r) == "ifrs-full_NoncontrollingInterests" or _nm(r).startswith("비지배지분") for r in _sj(rows, "BS")
               if (num(r.get("thstrm_amount")) or 0) != 0)


def _ni_row(rows: list[dict], consolidated: bool) -> tuple[dict | None, str | None]:
    for kinds in (("IS",), ("CIS",)):
        st = _sj(rows, *kinds)
        if not st:
            continue
        if consolidated:
            r = next((r for r in st if _id(r) in ID_NI_PARENT), None)
            if not r:  # 이름에 '순이익·순손실·순익'이 있는 '지배…' 행 (2026-12-28 실제: '지배기업소유주지분순익'이 당기순이익 행보다 앞에 옴)
                r = next((r for r in st if PARENT_RX.search(_nm(r)) and re.search(r"순이익|순손실|순손익|순익|당기", _nm(r)) and not PARENT_NI_NOT.search(_nm(r))), None)
            if not r:  # 이름으로: 당기순이익 다음의 첫 '지배기업…' 행 (총포괄손익 귀속 행보다 앞)
                start = next((i for i, r in enumerate(st) if _id(r) in ID_NI or NI_NAME_RX.search(_nm(r))), None)
                if start is not None:
                    r = next((r for r in st[start + 1 :] if PARENT_RX.search(_nm(r)) and not PARENT_NI_NOT.search(_nm(r))), None)
            if r:
                return r, "지배주주순이익"
        r = next((r for r in st if _id(r) in ID_NI), None) or next((r for r in st if NI_NAME_RX.search(_nm(r)) and "귀속" not in _nm(r) and "주당" not in _nm(r)), None)
        if r:  # 연결인데 귀속 행이 없음: 비지배지분이 없으면 지배주주순이익과 같음
            return r, "지배주주순이익" if consolidated and not _has_nci(rows) else "당기순이익"
    return None, None


def net_income(rows: list[dict], col: str, consolidated: bool) -> tuple[float | None, str | None]:
    r, k = _ni_row(rows, consolidated)
    return (eok1(r.get(col)), k) if r else (None, None)


def net_income_cum(rows: list[dict], consolidated: bool) -> tuple[float | None, float | None, str | None]:
    """분·반기 보고서: (당기 누적, 전기 같은 기간 누적, 종류)"""
    r, k = _ni_row(rows, consolidated)
    if not r:
        return None, None, None
    pick = lambda *cols: next((eok1(r.get(c)) for c in cols if eok1(r.get(c)) is not None), None)
    return pick("thstrm_add_amount", "thstrm_amount"), pick("frmtrm_add_amount", "frmtrm_q_amount", "frmtrm_amount"), k


# ── 현금흐름표: 감가상각비 ──
DA_RX = re.compile(r"상각비")
DA_NOT = re.compile(r"처분|손상|환입|이익|손실|채권|대손|평가|외화|충당|환산|이연|사채|할인|할증|현재가치|차금")
ID_DEP = {"ifrs-full_AdjustmentsForDepreciationExpense"}
ID_AMORT = {"ifrs-full_AdjustmentsForAmortisationExpense"}
ID_DA = {"ifrs-full_AdjustmentsForDepreciationAndAmortisationExpense"}


def depreciation(rows: list[dict], col: str) -> dict:
    """{da: 감가상각비(+무형자산상각비) 합, da_amort: 무형자산상각 포함 여부, da_items}. 현금흐름표에 따로 없으면(주석에만) None"""
    cf = _sj(rows, "CF")
    items, seen = [], set()
    for r in cf:
        n, i, v = _nm(r), _id(r), eok1(r.get(col))
        if v is None or v <= 0:
            continue
        if i in ID_DEP | ID_AMORT | ID_DA or (DA_RX.search(n) and not DA_NOT.search(n)):
            key = (n, v)
            if key in seen:
                continue
            seen.add(key)
            items.append([r.get("account_nm", "").strip(), v, i])
    if not items:
        return {"da": None, "da_amort": None}
    # 무형자산상각 포함: 표준계정ID, 또는 이름에 '무형'·'및', 또는 '감가'·'사용권' 없는 '…상각비'(개발비상각비 등)
    amort = any(i in ID_AMORT | ID_DA or "무형" in n or "및" in n or ("감가" not in n and "사용권" not in n) for n, _, i in items)
    return {"da": round(sum(v for _, v, _ in items), 1), "da_amort": amort, "da_items": [[n, v] for n, v, _ in items]}


# ── 주식 수·배당 ──
def share_counts(rows: list[dict]) -> dict:
    """보통주 발행주식 총수·자기주식수·유통주식수, 보통주 외(우선주·종류주식 등) 발행 총수"""
    out: dict = {}
    is_common = lambda se: "보통" in se or "의결권있는" in se
    if not any(is_common(norm(r.get("se", ""))) for r in rows):  # 보통주만 있는 회사는 '합계' 한 줄일 때가 있음
        rows = [dict(r, se="보통주") for r in rows if norm(r.get("se", "")) == "합계"]
    for r in rows:
        se = norm(r.get("se", ""))
        if is_common(se):
            out.update(common=_int(r.get("istc_totqy")), treasury=_int(r.get("tesstk_co")), float=_int(r.get("distb_stock_co")), base=r.get("stlm_dt"))
        elif se and not re.search(r"합계|비고|^계$|소계", se) and _int(r.get("istc_totqy")):  # 우선주·종류주식·의결권 없는 주식 (2026-12-28 실제)
            out["pref"] = (out.get("pref") or 0) + _int(r.get("istc_totqy"))
    return out


def _int(v) -> int | None:
    x = num(v)
    return None if x is None else int(x)


def dividends(rows: list[dict], year: int) -> dict[int, int | None]:
    """보통주 주당 현금배당금(원) {연도: 원}. '-'(배당 없음)는 0.
    주식 종류 칸: '보통주'·'보통주식'·'의결권 있는 주식', 보통주만 있는 회사는 '-'(첫 줄) — 2026-12-28 실제 확인"""
    cand = [r for r in rows if "주당현금배당금" in norm(r.get("se", ""))]
    knd = lambda r: norm(r.get("stock_knd") or "")
    pick = next((r for r in cand if "보통" in knd(r) or "의결권있는" in knd(r)), None)
    if pick is None:
        pick = next((r for r in cand if knd(r) in ("", "-") and not re.search(r"우선|종류|없는", knd(r))), None)
    for r in [pick] if pick else []:
            out = {}
            for k, y in (("thstrm", year), ("frmtrm", year - 1), ("lwfr", year - 2)):
                s = str(r.get(k) or "").strip()
                out[y] = 0 if s == "-" else _int(s)
            return out
    return {}


# ── 감가상각비: 현금흐름표 본문에 없으면 사업보고서 주석에서 (2026-12-28 사용자 요청) ──
# 「영업활동에서 창출된 현금」(현금흐름 조정) 표를 먼저, 없으면 「비용의 성격별 분류」 표. 판매비와관리비 표는 일부라서 안 씀.
NOTE_CF = re.compile(r"현금\s*흐름|영업\s*활동|영업으로부터|창출된\s*현금|조\s*정")
NOTE_NATURE = re.compile(r"성격별|비용의\s*(분류|성격)|비용\s*분류")
NOTE_NOT = re.compile(r"판매비|관리비|매출원가|제조원가|유형자산의\s*변동|무형자산의\s*변동|장부금액|취득원가|손상|리스|사용권자산의|투자부동산의|세그먼트|부문|법인세|이연|세무|일시적")


def da_from_notes(doc: str, consolidated: bool) -> dict | None:
    """사업보고서 원문 → {cur, prior(억원), amort, items, src} 또는 None. 연결이면 연결 주석, 개별이면 (별도) 재무제표 주석만."""
    import fin as FN

    marks = FN.sections(doc)
    want = "연결" if consolidated else "별도"
    has_toc = any(md in ("연결", "별도") for _, md, _ in marks)
    best = None
    for m in re.finditer(r"(?is)<TABLE[^>]*>.*?</TABLE>", doc):
        md, sub = FN._mode(marks, m.start())
        if has_toc and md != want:
            continue
        table = m.group(0)
        if "상각비" not in table:
            continue
        pre = doc[max(0, m.start() - 1500):m.start()]
        ctx = re.sub(r"\s+", " ", f"{sub} {FN.title(pre)}")
        if NOTE_NOT.search(FN.title(pre)) or NOTE_NOT.search(sub or ""):
            continue
        prio = 1 if NOTE_CF.search(ctx) else 2 if NOTE_NATURE.search(ctx) else None
        if prio is None:
            continue
        tail = re.sub(r"\s+", "", FN.title(pre))[-12:]
        g, head_n = FN.grid(table)
        labels = FN._col_labels(g, head_n)
        if not any(FN.CURP.search(l) or FN.PRIOR.search(l) for l in labels) and FN.PRIOR.search(tail) and not FN.CURP.search(tail):
            continue  # 당기·전기를 표 두 개로 나눠 적은 회사의 '전기' 표 (2026-12-28 실제)
        cur_cols, prior_cols = FN._pick_cols(labels, True), FN._pick_cols(labels, False)
        if not cur_cols:  # 기간 머리가 없으면 첫 숫자 칸이 당기
            nums = [i for i in range(1, max((len(r) for r in g), default=0)) if any(i < len(r) and FN._num(r[i]) is not None for r in g[head_n:])]
            cur_cols, prior_cols = nums[:1], nums[1:2]
        unit = FN._unit(pre, FN.text(table))
        if not cur_cols or not unit:
            continue
        items, seen = [], set()
        for r in g[head_n:]:
            label = " ".join(dict.fromkeys(c for i, c in enumerate(r) if c and FN._num(c) is None and i not in cur_cols and i not in prior_cols))
            n = norm(label)
            if not DA_RX.search(n) or DA_NOT.search(n) or len(n) > 40 or re.search(r"합계|소계|^계$", n):
                continue
            pick = lambda cols: next((FN._num(r[i]) for i in cols if i < len(r) and FN._num(r[i]) is not None), None)
            cur, prior = pick(cur_cols), pick(prior_cols)
            if cur is None or (n, cur) in seen:
                continue
            seen.add((n, cur))
            items.append([label[:40], abs(cur) * unit / EOK, abs(prior) * unit / EOK if prior is not None else None])
        if not items:
            continue
        cur_t = sum(x[1] for x in items)
        prior_t = sum(x[2] for x in items) if all(x[2] is not None for x in items) else None
        if cur_t <= 0 or (prior_t and not prior_t / 4 <= cur_t <= prior_t * 4):
            continue  # 당기·전기가 4배 넘게 차이 나면 다른 칸(기능별 일부 등)을 읽은 것으로 보고 버림 (2026-12-28 실제: 성격별 표의 판관비 칸)
        cand = (prio, {"cur": round(sum(x[1] for x in items), 1),
                       "prior": round(sum(x[2] for x in items), 1) if all(x[2] is not None for x in items) else None,
                       "amort": any("무형" in x[0] or "및" in x[0] or ("감가" not in x[0] and "사용권" not in x[0]) for x in items),
                       "items": [[x[0], round(x[1], 1)] for x in items],
                       "src": f"{'연결' if consolidated else '별도'} 주석 「{FN.title(pre)[-40:]}」"})
        if best is None or cand[0] < best[0]:
            best = cand
            if prio == 1:
                break
    return best[1] if best else None
