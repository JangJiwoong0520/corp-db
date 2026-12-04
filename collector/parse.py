"""DART 응답 → 화면용 값 (가상 데이터로 테스트: tests/)."""

from __future__ import annotations

import datetime as dt
import re

EOK = 100_000_000


def num(s) -> float | None:
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    if s in ("", "-"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def eok(won, digits: int = 0):
    v = num(won)
    if v is None:
        return None
    r = round(v / EOK, digits)
    return int(r) if digits == 0 else r


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


# ── 재무: 다중회사 주요계정 (fnlttMultiAcnt) ──
MULTI_ACCOUNTS = {
    "매출액": "rev",
    "영업이익": "op",
    "당기순이익": "ni",
    "자산총계": "ta",
    "부채총계": "tl",
    "자본총계": "te",
}


def multi_financials(rows: list[dict], cumulative: bool = False) -> dict[str, dict]:
    """종목코드별 {rev, op, ni, ta, tl, te(억원), opm(%), dr(%), fs} — 연결(CFS) 우선, 없으면 개별"""
    raw: dict[tuple[str, str], dict] = {}
    for r in rows:
        key = MULTI_ACCOUNTS.get(norm(r.get("account_nm", "")))
        code = (r.get("stock_code") or "").strip()
        if not key or not code:
            continue
        amt = r.get("thstrm_amount")
        if cumulative and r.get("sj_div") in ("IS", "CIS") and (r.get("thstrm_add_amount") or "").strip() not in ("", "-"):
            amt = r.get("thstrm_add_amount")  # 분기·반기 손익은 누적 금액
        raw.setdefault((code, r.get("fs_div") or ""), {})[key] = eok(amt)
    out: dict[str, dict] = {}
    for (code, fs), vals in raw.items():
        if code in out and out[code]["fs"] == "CFS":
            continue
        if fs == "CFS" or code not in out:
            out[code] = {"fs": fs, **vals}
    for v in out.values():
        v["opm"] = round(v["op"] / v["rev"] * 100, 1) if v.get("rev") and v.get("op") is not None else None
        v["dr"] = round(v["tl"] / v["te"] * 100) if v.get("te") and v["te"] > 0 and v.get("tl") is not None else None
    return out


# ── 현금: 전체 재무제표 (fnlttSinglAcntAll) ──
def cash_from_statements(rows: list[dict]) -> int | None:
    for r in rows:
        if r.get("sj_div") == "BS" and r.get("account_id") == "ifrs-full_CashAndCashEquivalents":
            v = eok(r.get("thstrm_amount"))
            if v is not None:
                return v
    for r in rows:
        if r.get("sj_div") == "BS" and norm(r.get("account_nm", "")) == "현금및현금성자산":
            v = eok(r.get("thstrm_amount"))
            if v is not None:
                return v
    return None


# ── 최대주주 (hyslrSttus) ──
def major_holder(rows: list[dict]) -> dict:
    """최대주주 이름과 최대주주+특수관계인 합계 지분율(보통주)"""
    common = [r for r in rows if "보통" in (r.get("stock_knd") or "") or not r.get("stock_knd")]
    rows = common or rows
    is_total = lambda r: norm(r.get("nm", "")) in ("계", "합계", "소계") or norm(r.get("relate", "")) in ("계", "합계")
    people = [r for r in rows if not is_total(r)]
    total = None
    for r in rows:
        if is_total(r):
            total = num(r.get("trmend_posesn_stock_qota_rt"))
    if not total:  # 합계 줄이 없거나 0으로 적힌 경우 → 개별 합산
        vals = [num(r.get("trmend_posesn_stock_qota_rt")) for r in people]
        vals = [v for v in vals if v is not None]
        total = round(sum(vals), 2) if vals and sum(vals) > 0 else None
    name = next((r.get("nm") for r in people if "본인" in (r.get("relate") or "") or "최대주주" in (r.get("relate") or "")), None)
    if not name and people:
        name = max(people, key=lambda r: num(r.get("trmend_posesn_stock_qota_rt")) or 0).get("nm")
    return {"mh": (name or "").strip() or None, "mhr": total}


# ── 대표 나이 (exctvSttus) ──
def ceo_age(rows: list[dict], today: dt.date) -> int | None:
    ages = []
    for r in rows:
        title = (r.get("ofcps") or "") + " " + (r.get("chrg_job") or "")
        if "대표" not in title:
            continue
        m = re.search(r"(\d{4})\D+(\d{1,2})", r.get("birth_ym") or "")
        if not m:
            continue
        y, mo = int(m.group(1)), int(m.group(2))
        ages.append(today.year - y - (1 if today.month < mo else 0))
    return max(ages) if ages else None


# ── 주식 총수 (stockTotqySttus) ──
def shares(rows: list[dict]) -> dict:
    pick = None
    for r in rows:
        if norm(r.get("se", "")) == "합계":
            pick = r
    if pick is None:
        pick = next((r for r in rows if "보통" in (r.get("se") or "")), None)
    if not pick:
        return {}
    total = num(pick.get("istc_totqy"))
    tre = num(pick.get("tesstk_co"))
    return {
        "sh": int(total) if total else None,
        "tsr": round(tre / total * 100, 2) if total and tre is not None else None,
    }


# ── 직원 (empSttus) ──
def employees(rows: list[dict]) -> dict:
    tot = [r for r in rows if norm(r.get("fo_bbm", "")) in ("합계", "전체", "계") or norm(r.get("sexdstn", "")) in ("합계", "계")]
    use = tot or rows
    cnt = sum(num(r.get("sm")) or 0 for r in use)
    sal = [num(r.get("jan_salary_am")) for r in use if num(r.get("jan_salary_am"))]
    ten = [num(r.get("avrg_cnwk_sdytrn")) for r in use if num(r.get("avrg_cnwk_sdytrn"))]
    return {
        "emp": int(cnt) if cnt else None,
        # 1인 평균 급여: 원 → 백만원
        "sal": round(sum(sal) / len(sal) / 1_000_000) if sal else None,
        "ten": round(sum(ten) / len(ten), 1) if ten else None,
    }


# ── 회사채 미상환 잔액 (cprndNrdmpBlce) ──
def bond_balance(rows: list[dict]) -> int | None:
    for r in rows:
        if norm(r.get("remndr_exprtn1", "")) == "합계" or norm(r.get("remndr_exprtn2", "")) == "합계":
            v = num(r.get("sm"))
            if v is not None:
                return round(v / EOK)
    vals = [num(r.get("sm")) for r in rows if num(r.get("sm")) is not None]
    return round(sum(vals) / EOK) if vals else None


# ── 배당 (alotMatter) ──
def payout(rows: list[dict]) -> float | None:
    for r in rows:
        if "현금배당성향" in norm(r.get("se", "")):
            return num(r.get("thstrm"))
    return None


# ── 감사인 (accnutAdtorNmNdAdtOpinion) ──
def auditor(rows: list[dict]) -> dict:
    for r in rows:
        if "당기" in (r.get("bsns_year") or "") or r.get("adtor"):
            return {"aud": (r.get("adtor") or "").strip() or None, "audop": (r.get("adt_opinion") or "").strip() or None}
    return {}


# ── 주요사항보고서 분류 (list.json report_nm) ──
EVENT_TYPES = [
    ("전환사채권발행결정", "CB"),
    ("신주인수권부사채권발행결정", "BW"),
    ("교환사채권발행결정", "EB"),
    ("유무상증자결정", "RI"),
    ("유상증자결정", "RI"),
    ("자기주식취득결정", "TQ"),
]


def event_type(report_nm: str) -> str | None:
    n = norm(report_nm)
    if "철회" in n:
        return None
    for key, t in EVENT_TYPES:
        if key in n:
            return t
    return None


# ── 공모 일정 문자열 → 날짜들 ──
def dates_in(s: str) -> list[str]:
    out = []
    for y, m, d in re.findall(r"(20\d{2})\D{1,3}(\d{1,2})\D{1,3}(\d{1,2})", s or ""):
        try:
            out.append(dt.date(int(y), int(m), int(d)).isoformat())
        except ValueError:
            pass
    return out


def ipo_stage(today: dt.date, reports: list[str], listed: bool, sbd: list[str], lst: str | None = None) -> str:
    names = [norm(r) for r in reports]
    if any("철회" in n for n in names):
        return "철회"
    if listed or (lst and today.isoformat() >= lst):
        return "상장"
    if any("증권발행실적보고서" in n for n in names):
        return "납입·상장대기"
    t = today.isoformat()
    if sbd:
        if t < sbd[0]:
            return "청약예정" if any("발행조건확정" in n for n in names) else "수요예측"
        if t <= sbd[-1]:
            return "청약중"
        return "납입·상장대기"
    return "증권신고서"


REGIONS = {"서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주", "대전": "대전", "울산": "울산",
           "세종": "세종", "경기": "경기", "강원": "강원", "충청북": "충북", "충북": "충북", "충청남": "충남", "충남": "충남",
           "전라북": "전북", "전북": "전북", "전라남": "전남", "전남": "전남", "경상북": "경북", "경북": "경북",
           "경상남": "경남", "경남": "경남", "제주": "제주"}


# 영문 주소 (경기도 광주시 'Gwangju-si, Gyeonggi-do'가 광주로 잡히지 않게 gyeonggi를 먼저)
REGIONS_EN = {"gyeonggi": "경기", "seoul": "서울", "busan": "부산", "daegu": "대구", "incheon": "인천", "daejeon": "대전",
              "ulsan": "울산", "sejong": "세종", "gangwon": "강원", "chungcheongbuk": "충북", "chungbuk": "충북",
              "chungcheongnam": "충남", "chungnam": "충남", "jeollabuk": "전북", "jeonbuk": "전북", "jeollanam": "전남",
              "jeonnam": "전남", "gyeongsangbuk": "경북", "gyeongbuk": "경북", "gyeongsangnam": "경남", "gyeongnam": "경남",
              "jeju": "제주", "gwangju": "광주"}
REGION_NAMES = set(REGIONS.values()) | {"해외"}


def region(addr: str) -> str | None:
    """주소 → 시·도 약칭 (예: 서울특별시 → 서울). 앞에 우편번호가 붙거나 영문 주소여도 찾고, 국내 시·도가 없으면 '해외'"""
    a = (addr or "").strip()
    if not a:
        return None
    for tok in a.split()[:4]:
        tok = tok.strip("(),")
        for k, v in REGIONS.items():
            if tok.startswith(k):
                return v
    low = a.lower()
    for k, v in REGIONS_EN.items():
        if re.search(rf"\b{k}", low):
            return v
    return "해외"


def fsc_date(s: str | None) -> str | None:
    """금융위원회 기업기본정보 날짜 '02/04/23'(YY/MM/DD) 또는 'YYYYMMDD' → YYYY-MM-DD ('00010101' 같은 빈 값은 None)"""
    s = (s or "").strip()
    m = re.fullmatch(r"(\d{2})/(\d{1,2})/(\d{1,2})", s)
    if m:
        yy = int(m.group(1))
        y = 2000 + yy if yy <= dt.date.today().year % 100 + 1 else 1900 + yy
        mo, d = int(m.group(2)), int(m.group(3))
    else:
        m = re.fullmatch(r"(\d{4})[-/.]?(\d{2})[-/.]?(\d{2})", s)
        if not m:
            return None
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 1950:
        return None
    try:
        return dt.date(y, mo, d).isoformat()
    except ValueError:
        return None


def listing_dates(item: dict) -> dict:
    """기업기본정보 항목 → {'Y': 코스피 상장일, 'K': 코스닥 상장일, 'X': KRX 상장일} (있는 것만)"""
    out = {}
    for k, m in (("enpXchgLstgDt", "Y"), ("enpKosdaqLstgDt", "K"), ("enpKrxLstgDt", "X")):
        d = fsc_date(item.get(k))
        if d:
            out[m] = d
    return out


def first_listing(lds: dict | None) -> str | None:
    """처음 상장한 날: 코스피·코스닥 중 이른 날 (이전상장은 처음 날 기준), 둘 다 없으면 KRX 상장일"""
    lds = lds or {}
    main = [v for k, v in lds.items() if k in ("Y", "K")]
    return min(main) if main else lds.get("X")


def is_equity_registration(report_nm: str) -> bool:
    """공모주 판단: 증권신고서(지분증권)만 (투자설명서·일괄신고서·채무증권·투자계약증권·합병·분할 등 제외)"""
    return "증권신고서(지분증권)" in norm(report_nm)


REPORT_CODES = {3: "11013", 6: "11012", 9: "11014", 12: "11011"}
REPORT_LABEL = {"11013": "1분기", "11012": "반기", "11014": "3분기", "11011": "사업보고서"}


def report_period(report_nm: str) -> tuple[int, str] | None:
    """'분기보고서 (2026.09)' → (2026, '11014')  — 정기보고서의 사업연도와 보고서 코드"""
    n = norm(report_nm)
    if not any(k in n for k in ("사업보고서", "반기보고서", "분기보고서")):
        return None
    m = re.search(r"\((\d{4})\.(\d{2})\)", n)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    code = REPORT_CODES.get(mo)
    if not code:  # 12월 결산이 아닌 회사: 보고서 종류로 판단
        code = "11011" if "사업보고서" in n else "11012" if "반기" in n else "11014"
    return y, code


def period_label(year: int, code: str) -> str:
    lab = REPORT_LABEL.get(code, "")
    return f"{year} 사업보고서" if code == "11011" else f"{year} {lab} 보고서"


LISTING_KEYS = ("상장예정일", "매매개시예정일", "상장(예정)일", "매매개시일", "신규상장예정일", "상장일", "상장예정", "매매개시")


def html_text(doc: str) -> str:
    import html as _html
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", doc or "")
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", _html.unescape(t))


def listing_ok(d: str | None, after: str | None, days: int = 30) -> bool:
    """상장일 후보가 그럴듯한지: after(청약·납입 기준일)보다 뒤이고 30일 안, 거래일(평일, 1/1·12/31 휴장일 제외)"""
    if not d:
        return False
    day = dt.date.fromisoformat(d)
    if day.weekday() >= 5 or d[5:] in ("01-01", "12-31"):
        return False
    if not after:
        return True
    return after < d <= (dt.date.fromisoformat(after) + dt.timedelta(days=days)).isoformat()


def listing_date(doc: str, after: str | None = None) -> str | None:
    """증권신고서·투자설명서 원문에서 상장(매매개시) 예정일. 날짜가 정해져 있지 않으면 None
    after: 이 날짜(YYYY-MM-DD) 뒤 30일 안의 거래일만 인정 (원문 속 과거 사례·보호예수 날짜 등을 잘못 읽지 않게)"""
    text = html_text(doc)
    flat = text.replace(" ", "")
    # 1) "상장예정일 : 2026년 12월 3일" 처럼 날짜가 뒤에 오는 경우
    for key in LISTING_KEYS:
        for m in re.finditer(re.escape(key), flat):
            ds = [d for d in dates_in(flat[m.end(): m.end() + 40])[:1] if listing_ok(d, after)]
            if ds:
                return ds[0]
    # 2) 일정표 "2026년 12월 3일 | 상장 예정" 처럼 날짜가 앞에 오는 경우 (바로 앞 날짜)
    if after:
        for key in ("상장", "매매개시"):
            for m in re.finditer(re.escape(key), flat):
                ds = dates_in(flat[max(0, m.start() - 30): m.start()])
                if ds and listing_ok(ds[-1], after):
                    return ds[-1]
    return None


def listing_floor(sbd: list[str] | None, pymd: str | None, first: str | None) -> str | None:
    """상장일은 이 날짜보다 뒤여야 함: 청약 마지막 날·납입일, (둘 다 없으면) 신고서 제출일"""
    cands = []
    if sbd:
        cands.append(sbd[-1])
    if pymd:
        cands.append(pymd)
    if not cands and first and len(first) == 8:
        cands.append(f"{first[:4]}-{first[4:6]}-{first[6:]}")
    return max(cands) if cands else None


def _url(u: str | None) -> str | None:
    u = (u or "").strip()
    if not u or u in ("-", "없음"):
        return None
    return u if u.startswith(("http://", "https://")) else "http://" + u


def contacts(info: dict) -> dict:
    """DART 기업개황 → 홈페이지·IR 페이지·대표번호"""
    tel = (info.get("phn_no") or "").strip()
    return {"hm": _url(info.get("hm_url")), "ir": _url(info.get("ir_url")), "tel": tel if tel and tel != "-" else None}


# ── 공모 원문: 수요예측 일시 · 보호예수(의무보유) · 기관 확약 ─────────────────────────
def _flat(doc: str) -> str:
    return re.sub(r"\s+", "", html_text(doc))


def demand_dates(doc: str) -> list[str] | None:
    """증권신고서·투자설명서의 '수요예측 일시 2026년 11월 26일(목) ~ 2026년 12월 02일(수)' → [시작, 끝]
    정정 전·후가 함께 실리므로 마지막(본문) 것을 쓴다."""
    pat = re.compile(r"수요예측(?:일시|기간|일정)[:：]?(20\d{2})년(\d{1,2})월(\d{1,2})일(?:\([^)]{1,3}\))?"
                     r"(?:~(?:(20\d{2})년)?(?:(\d{1,2})월)?(\d{1,2})일)?")
    found = None
    for m in pat.finditer(_flat(doc)):
        y, mo, d, y2, mo2, d2 = m.groups()
        try:
            s = dt.date(int(y), int(mo), int(d))
            e = dt.date(int(y2 or y), int(mo2 or mo), int(d2)) if d2 else s
        except ValueError:
            continue
        if e < s and not mo2:  # '11월 30일 ~ 2일' 처럼 달이 바뀐 경우
            e = dt.date(e.year + (e.month == 12), e.month % 12 + 1, e.day)
        if e >= s and (e - s).days <= 14:
            found = [s.isoformat(), e.isoformat()]
    return found


PERIOD = re.compile(r"(?:(\d+)년)?\s*(?:(\d+)개월)?\s*(?:(\d+)일)?")


def period(text: str) -> tuple[str, int, int] | None:
    """'상장일로부터 2년6개월' / '상장 후 1개월' / '15일' → ('2년 6개월', 30개월, 0일)"""
    t = re.sub(r"\s+", "", text or "")
    if not t or re.search(r"20\d{2}년", t):
        return None
    t = re.sub(r"^(상장일로부터|상장일부터|상장후|상장일이후|상장일후)", "", t)
    m = PERIOD.fullmatch(t) or PERIOD.match(t)
    if not m or not any(m.groups()):
        return None
    y, mo, d = (int(x) if x else 0 for x in m.groups())
    label = " ".join(x for x in (f"{y}년" if y else "", f"{mo}개월" if mo else "", f"{d}일" if d else "") if x)
    return label, y * 12 + mo, d


def _cells(tr: str) -> list[str]:
    return [re.sub(r"\s+", " ", html_text(c)).strip() for c in re.findall(r"(?is)<T[DHE][^>]*>.*?</T[DHE]>", tr)]


def _cat(raw: str) -> str | None:
    t = re.sub(r"\s+", "", raw)
    if t.startswith("공모") or "일반청약" in t:  # 공모주주·공모주식(수): 기관 확약은 증권발행실적보고서에서 따로
        return None
    if "최대주주" in t:
        return "최대주주 등"
    if "벤처" in t:
        return "벤처금융(VC)"
    if "상장주선인" in t or t.startswith("의무인수"):
        return "상장주선인(주관사)"
    if "우리사주" in t:
        return "우리사주조합"
    m = re.fullmatch(r"(\d+)%(이상|미만)(?:소유|주요)?주주", t)
    if m:
        return f"{m.group(1)}% {m.group(2)} 주주"
    return re.sub(r"\s+", " ", raw).strip() or None


def lockup_table(doc: str) -> list[list] | None:
    """투자설명서 '공모 후 지분율 및 의무보유(매각제한) 기간' 표 → [[구분, 기간, 개월, 일, 주식수, 지분율, [이름…]], …]
    구분·기간별로 합친다. 같은 낱말이 든 위험 안내 상자도 있으므로 뒤에서부터 읽히는 표를 쓴다(정정 전·후 중 본문)."""
    tables = [t for t in re.findall(r"(?is)<TABLE.*?</TABLE>", doc or "")
              if "유통가능" in t[:20000] and ("매각제한" in t[:20000] or "의무보유" in t[:20000])]
    for t in reversed(tables):
        res = _lockup_rows([r for r in (_cells(tr) for tr in re.findall(r"(?is)<TR.*?</TR>", t)) if len(r) >= 3])
        if res:
            return res
    return None


def _lockup_rows(rows: list[list[str]]) -> list[list] | None:
    if not rows:
        return None
    width = max(len(r) for r in rows)
    head = re.sub(r"\s+", "", "".join("".join(r) for r in rows[:4]))
    i_lock = min((head.find(k) for k in ("매각제한물량", "매각제한주식", "의무보유물량", "의무보유주식") if head.find(k) >= 0), default=-1)
    i_free = min((head.find(k) for k in ("유통가능물량", "유통가능주식") if head.find(k) >= 0), default=-1)
    lock_first = 0 <= i_lock < i_free  # 매각제한 칸이 유통가능 칸보다 앞이면, 기간 앞 두 번째 (주식수, 지분율) 쌍이 매각제한
    out: dict[tuple, list] = {}
    cat = name = None
    for r in rows:
        if any(c in ("구분", "구 분") for c in r) or all(c in ("주식수", "지분율", "") for c in r):
            continue
        if any(k in re.sub(r"\s", "", r[0]) for k in ("소계", "총계", "합계")) or re.sub(r"\s", "", r[1]) in ("소계", "합계"):
            continue
        first_is_text = not re.fullmatch(r"[\d,.\-%\s]*", r[0] or "-")
        if first_is_text and len(r) == width:
            cat, name = _cat(r[0]), r[1]
        elif first_is_text:
            name = r[0]
        p_idx = next((i for i, c in enumerate(r) if i >= 2 and period(c) and ("상장" in c or re.fullmatch(r"[\d년개월일\s]+", c))), None)
        if p_idx is None or not cat:
            continue
        j = p_idx - 4 if lock_first and p_idx >= 4 else p_idx - 2
        sh = num(r[j])
        pct = num((r[j + 1] or "").replace("%", ""))
        if not sh:
            continue
        label, months, days = period(r[p_idx])
        v = out.setdefault((cat, label), [cat, label, months, days, 0, 0.0, []])
        v[4] += int(sh)
        v[5] = round(v[5] + (pct or 0), 2)
        if name and name not in v[6] and len(v[6]) < 4:
            v[6].append(name)
    return sorted(out.values(), key=lambda v: (v[2] * 31 + v[3], v[0])) or None


def lockup_timeline(doc: str) -> list[list] | None:
    """'상장일 유통가능 물량은 X주(Y%), 상장 후 1개월 뒤 추가 유통가능 물량은 …' → [[기간, 개월, 일, 주식수, 지분율], …] (상장일 = 0)"""
    flat = _flat(doc)
    i = flat.rfind("상장일유통가능물량은")
    if i < 0:
        return _timeline_cumulative(flat)
    seg = flat[i: i + 3000]
    m0 = re.match(r"상장일유통가능물량은([\d,]+)주?\((?:상장일기준)?([\d.]+)%", seg)
    out = [["상장일", 0, 0, int(num(m0.group(1)) or 0), num(m0.group(2))]] if m0 else []
    for m in re.finditer(r"상장후((?:\d+년)?(?:\d+개월)?(?:\d+일)?)뒤추가유통가능물량은([\d,]+)주?\((?:상장일기준)?([\d.]+)%", seg):
        p = period(m.group(1))
        if p:
            out.append([p[0], p[1], p[2], int(num(m.group(2)) or 0), num(m.group(3))])
    return out or None


def _timeline_cumulative(flat: str) -> list[list] | None:
    """'[기간별 유통가능 주식수] 상장일 유통가능 X주 Y% 상장후 1개월뒤 유통가능 …'(누적) → 증가분"""
    i = flat.rfind("상장일유통가능")
    if i < 0:
        return None
    seg = flat[i: i + 1500]
    pct = lambda x: num(x.replace(",", "."))  # noqa: E731  ('40,83%' 오타 대비)
    m0 = re.match(r"상장일유통가능(?:주식수|물량)?([\d,]+)주([\d.,]+)%", seg)
    if not m0:
        return None
    cum = [["상장일", 0, 0, int(num(m0.group(1)) or 0), pct(m0.group(2))]]
    for m in re.finditer(r"상장후((?:\d+년)?(?:\d+개월)?(?:\d+일)?)뒤유통가능(?:주식수|물량)?([\d,]+)주([\d.,]+)%", seg):
        p = period(m.group(1))
        if p:
            cum.append([p[0], p[1], p[2], int(num(m.group(2)) or 0), pct(m.group(3))])
    out = [cum[0]]
    for a, b in zip(cum, cum[1:]):
        if b[3] > a[3]:
            out.append([b[0], b[1], b[2], b[3] - a[3], round((b[4] or 0) - (a[4] or 0), 2)])
    return out


def inst_commit(doc: str) -> list[list] | None:
    """증권발행실적보고서 기관투자자 의무보유 확약 → [[기간, 개월, 일, 주식수], …]
    ① '확약 기간별 배정현황' 표(줄: '6개월 (확약) | … | 합계수량 | 비중')  ② 없으면 '…배정물량은 총 N주(6개월 확약 a주, …)' 문장"""
    out = []
    for t in re.findall(r"(?is)<TABLE.*?</TABLE>", doc or ""):
        if "확약" not in html_text(t[:3000]) and "미확약" not in html_text(t):
            continue
        rows = [_cells(tr) for tr in re.findall(r"(?is)<TR.*?</TR>", t)]
        if not any(r and re.sub(r"\s", "", r[0]) == "미확약" for r in rows):
            continue
        for r in rows:
            m = re.fullmatch(r"(\d+(?:개월|일))(?:확약)?", re.sub(r"\s", "", r[0]) if r else "")
            vals = r[1:]
            qty = num(vals[-2]) if len(vals) >= 2 else None  # 줄 끝은 '합계 수량 | 합계 비중'
            if m and qty and re.fullmatch(r"[\d,]+", vals[-2]):
                pp = period(m.group(1))
                out.append([pp[0], pp[1], pp[2], int(qty)])
        if out:
            break
    if not out:
        m = re.search(r"의무보유를확약한기관투자자의배정물량은총([\d,]+)주\(([^)]*)\)", _flat(doc))
        for p, sh in re.findall(r"(\d+(?:개월|일))확약([\d,]+)주", m.group(2)) if m else []:
            pp = period(p)
            if pp and num(sh):
                out.append([pp[0], pp[1], pp[2], int(num(sh))])
    return sorted(out, key=lambda v: (v[1] * 31 + v[2])) or None


def add_period(day: str, months: int, days: int) -> str:
    """상장일 + 기간 (월 단위는 같은 날짜, 없는 날이면 그 달 마지막 날)"""
    import calendar
    d = dt.date.fromisoformat(day)
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    d2 = dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))
    return (d2 + dt.timedelta(days=days)).isoformat()


def tidy_lockup(lk: list[list] | None) -> list[list] | None:
    """저장된 보호예수 줄에 구분 이름 규칙을 다시 적용 (원문을 다시 받지 않고)"""
    out: dict[tuple, list] = {}
    for cat, label, months, days, sh, pct, names in lk or []:
        c = _cat(cat)
        if not c:
            continue
        v = out.setdefault((c, label), [c, label, months, days, 0, 0.0, []])
        v[4] += sh
        v[5] = round(v[5] + (pct or 0), 2)
        v[6] += [n for n in names if n not in v[6]][: 4 - len(v[6])]
    return sorted(out.values(), key=lambda v: (v[2] * 31 + v[3], v[0])) or None


def is_ipo_results(doc: str) -> bool:
    """증권발행실적보고서가 신규상장 공모(IPO)의 것인지.
    실제 공시 확인(2026-12-03): IPO는 '상장일(매매개시일)'·'기업공개'가 있고 '수요예측' 낱말은 없을 때도 많음.
    상장사 유상증자는 '신주상장예정일'과 구주주 배정이 나옴."""
    flat = _flat(doc)
    return ("매매개시일" in flat or "기업공개" in flat or "신규상장" in flat) and "구주주" not in flat


def results_listing_date(doc: str, ref: str | None = None) -> str | None:
    """증권발행실적보고서 '상장일(매매개시일) 2026년 11월 18일' → 2026-11-18
    ('싱장일(매매개시일)' 같은 오타도. 비상장 때 공모라 '해당사항 없습니다'면 None)
    ref(실적보고서 접수일 YYYYMMDD)를 주면 연도 오타(전년도 그대로 등)를 접수일 근처로 바로잡음."""
    m = re.search(r"매매개시일\)?[:：]?(20\d{2})년(\d{1,2})월(\d{1,2})일", _flat(doc))
    if not m:
        return None
    try:
        d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    if ref:
        r = dt.date(int(ref[:4]), int(ref[4:6]), int(ref[6:8]))
        if not -30 <= (d - r).days <= 40:
            for y in (r.year, r.year + 1):
                try:
                    d2 = d.replace(year=y)
                except ValueError:
                    continue
                if -30 <= (d2 - r).days <= 40:
                    return d2.isoformat()
    return d.isoformat()
