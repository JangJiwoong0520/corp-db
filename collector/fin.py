"""공시 주석에서 금융상품 보유 내역 찾기 (규칙 기반, 표준 라이브러리만, 외부 AI 사용 안 함).

사업보고서·분기·반기보고서 원문(document.xml)의 표를 칸 합치기(ROWSPAN·COLSPAN)까지 풀어서
행 이름에 상품 키워드가 있으면 당기(말)·전기(말) 금액을 읽는다. 단위는 표 앞 글·표 첫 줄·칸 안에서 찾는다.
금융자산·현금성자산·미사용자금 운용내역 같은 표만 보고, 자기주식 신탁·차입 약정·주주 현황 표는 건너뛴다.
(2026-12-06 실제 공시 80곳·156건으로 형식 확인, 무작위 20건 원문 대조 20건 일치)
"""

from __future__ import annotations

import html as _html
import re

# 상품 종류: (코드, 화면 이름, 정규식) — 앞에서부터 먼저 맞는 것
TYPES = [
    ("IMA", "IMA", r"I\s*M\s*A|종합\s*(?:금융)?\s*투자\s*계좌"),
    ("발행어음", "발행어음", r"발행\s*어음"),
    ("ELB", "ELB", r"E\s*L\s*B|주가\s*연계\s*파생\s*결합\s*사채"),
    ("ELS", "ELS", r"E\s*L\s*S|주가\s*연계\s*증권"),
    ("DLB", "DLB", r"D\s*L\s*B|(?<!주가연계)파생\s*결합\s*사채"),
    ("DLS", "DLS", r"D\s*L\s*S|파생\s*결합\s*증권"),
    ("RP", "RP", r"R\s*P|환매\s*조건부\s*채권|환매\s*조건부"),
    ("MMF", "MMF", r"M\s*M\s*F"),
    ("MMW", "MMW", r"M\s*M\s*W"),
    ("CMA", "CMA", r"C\s*M\s*A"),
    ("랩", "랩", r"랩\s*어카운트|W\s*R\s*A\s*P|(?<![가-힣])랩(?![가-힣])"),
    ("신탁", "신탁", r"M\s*M\s*T|(?:특정\s*)?금전\s*신탁|예금\s*신탁|(?<![가-힣])신탁(?:상품|자산)?(?![가-힣])"),
]
MAIN_TYPES = {"IMA", "발행어음", "ELB", "ELS", "DLB", "DLS"}
ORDER = [c for c, _, _ in TYPES]
_TYPE_RX = [(c, n, re.compile(rf"(?<![A-Za-z])(?:{rx})(?![A-Za-z0-9])", re.I)) for c, n, rx in TYPES]
ANY = re.compile("|".join(f"(?:{rx.pattern})" for _, _, rx in _TYPE_RX), re.I)

# 자기주식 신탁계약 등 금융상품이 아닌 '신탁'
NOT_PRODUCT = re.compile(r"자기\s*주식|자사주|신탁\s*계약에\s*의한|수탁자\s*보유|담보신탁|토지신탁|부동산\s*신탁|임상|RP2D|"
                         r"담보\s*\(\s*[A-Za-z]+\s*\)", re.I)  # '예금담보(DLS)' — 회사 이름 약자(두산로지스틱스솔루션 등)

FIN_CTX = re.compile(r"금융\s*자산|금융\s*상품|현금\s*및\s*현금성|현금성\s*자산|운용\s*내역|공정\s*가치|예\s*금|투자\s*자산|유가\s*증권|단기\s*투자|매도\s*가능|상각후\s*원가")
BAD_CTX = re.compile(r"약정|담보|차입|대출|보증|주식\s*소유|주주|연구\s*개발|소송|임원|특수\s*관계|자기\s*주식|퇴직|사외\s*적립|종업원\s*급여")
UNITS = {"원": 1, "천원": 1_000, "백만원": 1_000_000, "억원": 100_000_000}
UNIT_RX = re.compile(r"단\s*위\s*[:：]?\s*(?:한국\s*)?(백만\s*원|천\s*원|억\s*원|원)(?![가-힣])")
INLINE_UNIT = re.compile(r"^\(?-?[\d,\.]+\)?\s*(백만원|천원|억원|원)$")

# 증권사 이름 (원문에 회사명이 그대로 있을 때만 표시)
BROKERS = [
    "미래에셋증권", "미래에셋대우", "한국투자증권", "NH투자증권", "KB증권", "삼성증권", "키움증권", "신한투자증권", "신한금융투자",
    "하나증권", "하나금융투자", "메리츠증권", "대신증권", "유안타증권", "교보증권", "한화투자증권", "현대차증권", "IBK투자증권",
    "LS증권", "이베스트투자증권", "DB증권", "DB금융투자", "신영증권", "유진투자증권", "SK증권", "부국증권", "BNK투자증권", "다올투자증권",
    "상상인증권", "케이프투자증권", "한양증권", "리딩투자증권", "흥국증권", "카카오페이증권", "토스증권", "iM증권", "하이투자증권",
    "우리투자증권", "코리아에셋투자증권", "한국증권금융",
]
_BROKER_RX = re.compile("|".join(re.escape(b) for b in sorted(BROKERS, key=len, reverse=True)))


def text(s: str) -> str:
    s = s or ""
    if 0 <= s.find(">") < (s.find("<") if "<" in s else len(s)):  # 잘린 태그 꼬리
        s = s[s.find(">") + 1:]
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", s or "")
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()


def kind(label: str) -> str | None:
    if not label or NOT_PRODUCT.search(label):
        return None
    for code, _, rx in _TYPE_RX:
        if rx.search(label):
            return code
    return None


def _num(s: str) -> float | None:
    s = (s or "").replace(",", "").replace(" ", "")
    m = INLINE_UNIT.match(s)
    if m:
        s = s[: -len(m.group(1))]
    if s in ("", "-", "–", "—"):
        return None
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-") or s.startswith("△")
    s = s.strip("()-△")
    if not re.fullmatch(r"\d+(?:\.\d+)?", s):
        return None
    v = float(s)
    return -v if neg else v


def _inline_unit(s: str) -> int | None:
    m = INLINE_UNIT.match((s or "").replace(",", "").replace(" ", ""))
    return UNITS[m.group(1)] if m else None


def grid(table: str) -> tuple[list[list[str]], int]:
    """표 → 칸 펼친 2차원 목록, 머리 줄 수. ROWSPAN/COLSPAN 반영."""
    rows = re.findall(r"(?is)<TR[^>]*>(.*?)</TR>", table)
    head_n = 0
    m = re.search(r"(?is)<THEAD[^>]*>(.*?)</THEAD>", table)
    if m:
        head_n = len(re.findall(r"(?is)<TR[^>]*>", m.group(1)))
    out: list[list[str]] = []
    carry: dict[int, tuple[int, str]] = {}  # 열 → (남은 줄, 값)
    for tr in rows:
        pending = re.findall(r"(?is)<(T[DHEU])([^>]*)>(.*?)</\1>", tr)
        row: list[str] = []
        col = 0
        while pending or any(c >= col for c in carry):
            if col in carry:
                left, val = carry[col]
                row.append(val)
                if left <= 1:
                    del carry[col]
                else:
                    carry[col] = (left - 1, val)
                col += 1
                continue
            if not pending:
                break
            _, attrs, body = pending.pop(0)
            cs = int((re.search(r"(?i)COLSPAN=\"?(\d+)", attrs) or [0, 1])[1])
            rs = int((re.search(r"(?i)ROWSPAN=\"?(\d+)", attrs) or [0, 1])[1])
            val = text(body)
            for k in range(max(cs, 1)):
                row.append(val)
                if rs > 1:
                    carry[col] = (rs - 1, val)
                col += 1
        out.append(row)
    if not head_n:
        for r in out:
            if any(_num(c) is not None and not re.fullmatch(r"(19|20)\d{2}", c.replace(",", "")) for c in r[1:]):
                break
            head_n += 1
        head_n = min(head_n, 3)
    return out, head_n


CUR = re.compile(r"당\s*(?:기|분기|반기)|당\s*기\s*말|기\s*말\s*잔\s*액|운용\s*금액|장부\s*금액|금\s*액|잔\s*액|공정\s*가치|평가\s*금액")
PRIOR = re.compile(r"전\s*\d*\s*(?:기|분기|반기|년)|\(전\)|기\s*초")
CURP = re.compile(r"당\s*\d*\s*(?:기|분기|반기)|\(당\)")
DROP = re.compile(r"취득\s*(?:원가|가액)|원\s*가|원\s*금|손\s*익|이자\s*율|수익\s*률|만기|수준|비\s*율|%|계약\s*기간|투자\s*기간|평가\s*기법|투입\s*변수|구\s*분|종\s*류|비\s*고|상품\s*명|발행|기관")


def _col_labels(g: list[list[str]], head_n: int) -> list[str]:
    width = max((len(r) for r in g), default=0)
    labels = []
    for c in range(width):
        parts = []
        for r in g[:head_n]:
            v = re.sub(r"\s+", "", r[c] if c < len(r) else "")
            if UNIT_RX.search(v) and len(v) < 20:  # '(단위: 천원)' 줄
                continue
            if v and v not in parts:
                parts.append(v)
        labels.append(" / ".join(parts))
    return labels


def _pick_cols(labels: list[str], cur: bool) -> list[int]:
    period = CURP if cur else PRIOR
    cols = [i for i, l in enumerate(labels) if i > 0 and period.search(l) and (not cur or not PRIOR.search(l))]
    if cur and not cols and not any(PRIOR.search(l) for l in labels):
        cols = [i for i, l in enumerate(labels) if i > 0 and CUR.search(l) and not DROP.search(l.split(" / ")[0])]
    if not cols:
        return []

    def rest(i):  # 기간 이름을 뺀 나머지 머리 (예: '취득원가 / 유동항목')
        return [x for x in labels[i].split(" / ") if not period.search(x)]

    keep = [i for i in cols if not any(DROP.search(x) for x in rest(i))]
    cols = keep or cols
    tot = [i for i in cols if any(re.search(r"합\s*계|^계$", x) for x in rest(i))]
    if tot:
        return tot[:1]
    book = [i for i in cols if any(re.search(r"장부", x) for x in rest(i))]
    if book and len(book) < len(cols):
        return book
    return cols


def _unit(pre: str, table_text: str) -> int | None:
    m = list(UNIT_RX.finditer(table_text[:400]))
    if m:
        return UNITS[m[-1].group(1).replace(" ", "")]
    m = list(UNIT_RX.finditer(text(pre)[-600:]))
    if m:
        return UNITS[m[-1].group(1).replace(" ", "")]
    return None


def table_items(pre: str, table: str) -> list[dict]:
    """한 표에서 상품 행들: {k, label, cur, prior(원), brokers}"""
    ttext = text(table)
    if not ANY.search(ttext):
        return []
    ctx = _between(pre)
    wide = text(pre)[-400:]
    head = _last_sentence(title(pre))  # 표 바로 앞 제목 한 문장 — 제외할 표인지는 이것만 보고 판단
    bad = BAD_CTX.search(head) and not re.search(r"운용\s*내역|금융\s*자산|금융\s*상품|현금\s*및\s*현금성", head)
    if not (FIN_CTX.search(ctx + " " + ttext[:200]) or FIN_CTX.search(wide)) or bad:
        return []
    g, head_n = grid(table)
    labels = _col_labels(g, head_n)
    cur_cols, prior_cols = _pick_cols(labels, True), _pick_cols(labels, False)
    tail = re.sub(r"\s+", "", title(pre))[-14:]
    if cur_cols and not prior_cols and not any(CURP.search(l) for l in labels) and PRIOR.search(tail) and not CURP.search(tail):
        cur_cols, prior_cols = [], cur_cols  # 머리에 기간이 없고 제목이 '② 제 24(전)기말' 같은 표
    unit = _unit(pre, ttext)
    skip = {i for i, l in enumerate(labels) if i > 0 and re.search(r"평가기법|투입변수|수준|기간|만기|이자율|수익률", l)}  # 행 이름에서 뺄 설명 칸
    out = []
    for r in g[head_n:]:
        if not r:
            continue
        # 행 이름: 숫자가 아닌 앞쪽 칸들 + 비고 칸
        name_cells = [c for i, c in enumerate(r) if _num(c) is None and i not in cur_cols and i not in prior_cols and i not in skip]
        label = " ".join(dict.fromkeys(c for c in name_cells if c))
        k = kind(label)
        if not k or (k == "신탁" and NOT_PRODUCT.search(head)):
            continue

        def amount(cols):
            vals, u = [], unit
            for i in cols:
                if i < len(r):
                    v = _num(r[i])
                    if v is not None:
                        vals.append(v)
                        u = _inline_unit(r[i]) or u
            if not vals or not u or sum(vals) <= 0:  # 음수는 보유액이 아님(부채·평가손실)
                return None
            return sum(vals) * u

        if len(label) > 100:  # 긴 설명 글 칸은 상품 행이 아님
            continue
        out.append({"k": k, "label": label[:120], "cur": amount(cur_cols), "prior": amount(prior_cols),
                    "brokers": sorted(set(_BROKER_RX.findall(label)))})
    return out


def _between(pre: str) -> str:
    """바로 앞 표가 끝난 뒤부터 이 표 앞까지의 글 (앞 표가 없으면 끝부분 400자).
    DART 원문은 '(기준일 : …) (단위 : 백만원)' 줄을 작은 표로 따로 두는 일이 많아, 그런 작은 표는 건너뛰어 그 앞 제목까지 붙인다."""
    s, out = pre, ""
    for _ in range(3):
        up = s.upper()
        i = up.rfind("</TABLE>")
        if i < 0:
            return (text(s)[-400:] + " " + out).strip()
        out = (text(s[i + 8:]) + " " + out).strip()
        j = up.rfind("<TABLE", 0, i)
        small = text(s[j:i + 8]) if j >= 0 else ""
        if j >= 0 and len(small) < 80 and (UNIT_RX.search(small) or "기준일" in small):
            out = (small + " " + out).strip()
            s = s[:j]
            continue
        return out
    return out


def _last_sentence(t: str) -> str:
    """제목 마지막 문장 — '전기말'처럼 짧으면 그 앞 문장도 붙임"""
    segs = [x.strip() for x in re.split(r"(?<=니다)\.|(?<=[다음])\.\s", t) if x.strip()]
    if not segs:
        return t
    return " ".join(segs[-2:]) if len(segs[-1]) < 15 else segs[-1]


def title(pre: str) -> str:
    """표 바로 앞 제목 문장 (단위·기준일 표시는 뗌). 앞 표 바로 뒤 짧은 제목('② 제 24(전)기말')이면 그 앞 글도 붙임"""
    t = _between(pre)
    if len(t) < 30:
        t = text(pre)[-110:]
    ms = [m for m in UNIT_RX.finditer(t) if len(t) - m.end() < 15]  # 표 바로 앞 단위 표시만
    if ms:
        t = t[: ms[-1].start()]
    t = re.sub(r"[\(\[]\s*(?:기준일\s*[:：][^)\]]*[\)\]]\s*[\(\[]?)?\s*$", "", t).strip()
    return t[-110:].strip()


# 정기보고서 목차(TITLE): 「III. 재무에 관한 사항」의 '3. 연결재무제표 주석' / '5. 재무제표 주석' / '7-2. 증권의 발행을 통해 조달된
# 자금의 사용실적' / '8. 기타 재무에 관한 사항'(공정가치평가 내역) (2026-12-06 실제 사업보고서·분기보고서로 확인).
# 금융업을 함께 하는 그룹(목차에 '(금융업)…' 절이 있음: 증권·보험·캐피탈 자회사)은 연결 주석·기타 재무에 자회사 영업 자산이
# 수조 원 섞이므로 별도 주석과 미사용자금 운용내역만 읽는다. 그 밖의 회사는 연결 주석·기타 재무도 읽는다.
_T_CONS = re.compile(r"^\d+\.연결재무제표주석")
_T_SEP = re.compile(r"^\d+\.재무제표주석")
_T_FUND = re.compile(r"^\d+(?:-\d+)?\.증권의발행을통해?조달된자금의사용")
_T_ETC = re.compile(r"^\d+\.기타재무에관한")
_T_OFF = re.compile(r"^\d+\.(?:연결)?재무제표$|^\d+\.배당에관한|^\d+\.증권의발행을통한|^[IVX]+\.")
BASIS = {"별도": "별도 주석", "연결": "연결 주석", "기타": "기타 재무(공정가치)", "자금": "미사용자금 운용내역", None: ""}
_SUB_SKIP = re.compile(r"퇴직|사외\s*적립|종업원\s*급여|확정\s*급여|급여\s*제도|특수\s*관계|금융업")


def sections(doc: str) -> list[tuple[int, str | None, str]]:
    """목차 제목 위치마다 (위치, 구역, 제목). 구역: '별도'·'자금'(읽음), '연결'·None(안 읽음)."""
    marks, mode = [], None
    for m in re.finditer(r"(?is)<TITLE[^>]*>(.*?)</TITLE>", doc):
        t = text(m.group(1))
        tn = re.sub(r"\s+", "", t)
        if _T_CONS.match(tn):
            mode = "연결"
        elif _T_SEP.match(tn):
            mode = "별도"
        elif _T_FUND.match(tn):
            mode = "자금"
        elif _T_ETC.match(tn):
            mode = "기타"
        elif _T_OFF.match(tn):
            mode = None
        marks.append((m.start(), mode, t))
    return marks


def fin_business(marks: list) -> bool:
    """금융업을 함께 하는 그룹인지 (목차에 '(금융업)사업의 개요' 같은 절)"""
    return any("(금융업)" in re.sub(r"\s+", "", t) for _, _, t in marks)


def _mode(marks: list, pos: int) -> tuple[str | None, str]:
    last = (None, "")
    for p, md, t in marks:
        if p > pos:
            break
        last = (md, t)
    return last


def _allowed(marks: list, pos: int, finbiz: bool | None = None) -> bool:
    if not any(md in ("별도", "연결") for _, md, _ in marks):
        return True  # 목차를 못 찾은 원문은 표 제목 규칙만으로 판단
    if finbiz is None:
        finbiz = fin_business(marks)
    last = _mode(marks, pos)
    if last[0] not in (("별도", "자금") if finbiz else ("별도", "자금", "연결", "기타")):
        return False
    sub = last[1]
    if _SUB_SKIP.search(sub):  # 퇴직급여(사외적립자산)·특수관계자 주석
        return False
    return not (re.search(r"부\s*채", sub) and not re.search(r"자\s*산|금융\s*상품", sub))  # 금융부채 주석


def scan(doc: str) -> dict:
    """원문 전체 → 종류별 대표 금액과 근거 (금융업 그룹은 별도 주석·미사용자금만, 그 밖은 연결·기타 재무도).
    대표 금액 = 같은 표 안 같은 종류 행의 합, 여러 표(공정가치 서열·미사용자금 등 중복) 중 가장 큰 값."""
    best: dict[str, dict] = {}
    mentions: dict[str, str] = {}
    marks = sections(doc)
    finbiz = fin_business(marks)
    for m in re.finditer(r"(?is)<TABLE[^>]*>.*?</TABLE>", doc):
        if not _allowed(marks, m.start(), finbiz):
            continue
        basis = _mode(marks, m.start())[0]
        pre = doc[max(0, m.start() - 1500):m.start()]
        items = table_items(pre, m.group(0))
        by: dict[str, list[dict]] = {}
        seen = set()
        for it in items:
            if it["cur"] is None and it["prior"] is None:
                continue
            key = (it["k"], it["label"], it["cur"], it["prior"])
            if key in seen:  # 같은 표에 이름·금액이 똑같은 행이 되풀이되면 한 번만
                continue
            seen.add(key)
            by.setdefault(it["k"], []).append(it)
        for k, its in by.items():
            cur = sum(i["cur"] for i in its if i["cur"])
            prior = sum(i["prior"] for i in its if i["prior"])
            rec = {"cur": cur or None, "prior": prior or None, "title": title(pre), "basis": BASIS.get(basis, ""),
                   "rows": [[i["label"], i["cur"], i["prior"]] for i in its][:8],
                   "brokers": sorted({b for i in its for b in i["brokers"]})}
            old = best.get(k)
            if not old or (rec["cur"] or 0, rec["prior"] or 0) > (old["cur"] or 0, old["prior"] or 0):
                best[k] = rec
    body = re.sub(r"(?is)<TABLE[^>]*>.*?</TABLE>", " ", doc)
    if any(md in ("별도", "연결") for _, md, _ in marks):  # 본문 언급도 읽는 구역에서만
        bounds = [p for p, _, _ in marks] + [len(doc)]
        keep = [doc[p:bounds[i + 1]] for i, (p, md, t) in enumerate(marks) if _allowed(marks, p, finbiz)]
        body = re.sub(r"(?is)<TABLE[^>]*>.*?</TABLE>", " ", " ".join(keep))
    flat = text(body)
    for mm in ANY.finditer(flat):
        s = flat[max(0, mm.start() - 120):mm.end() + 120]
        k = kind(mm.group(0))
        if k in MAIN_TYPES and k not in best and k not in mentions and not NOT_PRODUCT.search(s):
            mentions[k] = s
    return {"items": best, "mentions": mentions}


def base_date(report_nm: str) -> str | None:
    """'분기보고서 (2026.09)' → '2026-09-30' (보고 기간 끝날)"""
    import calendar

    m = re.search(r"\((\d{4})\.(\d{2})\)", report_nm or "")
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if not 1 <= mo <= 12:
        return None
    return f"{y:04d}-{mo:02d}-{calendar.monthrange(y, mo)[1]:02d}"


def eok(v: float | None) -> float | None:
    """원 → 억원 (1억 미만은 소수 둘째 자리)"""
    if not v:
        return None
    return round(v / 100_000_000, 2 if abs(v) < 100_000_000 else 1)


def compact(res: dict) -> dict:
    """scan() 결과를 저장용으로 줄임: 금액은 억원"""
    it = {}
    for k, v in res["items"].items():
        it[k] = {"cur": eok(v["cur"]), "prior": eok(v["prior"]), "title": v["title"][-110:], "basis": v.get("basis", ""),
                 "rows": [[lb[:80], eok(c), eok(p)] for lb, c, p in v["rows"][:6]], "brokers": v["brokers"]}
    return {"it": it, "mn": {k: s[:260] for k, s in res["mentions"].items()}}
