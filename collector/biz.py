"""회사가 하는 일: 사업보고서 「II. 사업의 내용」의 「1. 사업의 개요」 발췌와 「2. 주요 제품 및 서비스」 표 (사용자 요청 2026-12-31).

공시 문장을 그대로 발췌한다(요약·해석하지 않음, 외부 AI 사용 안 함). 원문은 OpenDART document.xml(본문)이고
목차 제목(TITLE)으로 구역을 찾는다: 'II. 사업의 내용' → '1. 사업의 개요' / '2. 주요 제품 및 서비스' (2026-12-06 금융상품 작업 때 실제 확인한 목차).
"""

from __future__ import annotations

import re

import fin as FN

BIZ_VERSION = 1
MAX_TEXT = 380

_T_OVERVIEW = re.compile(r"^\d+\.(?:\([^)]*\))?사업의개요")
_T_PRODUCTS = re.compile(r"^\d+\.(?:\([^)]*\))?주요(?:제품|상품|서비스)")
SUBJECT = re.compile(r"당사|회사는|연결실체|연결회사|당그룹|동사|지배회사|지배기업|우리")
VERB = re.compile(r"영위|제조|생산|판매|개발|제공|운영|서비스|공급|유통|수행|사업|설계|시공|운용|중개|수출|임대")
SKIP_SENT = re.compile(r"사업보고서|예측정보|참고하시기|참조하시기|기재하였|작성기준|※|별도로 기재|아래와 같|다음과 같|기준일|단위|본 보고서")


def _sections(doc: str) -> list[tuple[int, int, str]]:
    """목차 제목마다 (시작, 끝, 띄어쓰기 없앤 제목)"""
    ms = list(re.finditer(r"(?is)<TITLE[^>]*>(.*?)</TITLE>", doc))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(doc)
        out.append((m.end(), end, re.sub(r"\s+", "", FN.text(m.group(1)))))
    return out


HEAD_RX = re.compile(r"^(?:사업의\s*(?:개요|내용)(?:\s*\(요약\))?\s*|\(\d+\)\s*|[가-힣]{2,6}\s*개요\s*(?=당사|회사|연결|동사)|\[[^\]]{1,20}\]\s*)+")
IMG_RX = re.compile(r"\S+\.(?:jpe?g|png|gif|bmp)\b(?:\s+[^\s.]+_\d{4}[.\d]*)?", re.I)


def _sentences(t: str) -> list[str]:
    t = IMG_RX.sub(" ", re.sub(r"\s+", " ", t)).strip()
    parts = re.split(r"(?<=[다음함됨임])\.\s+|(?<=니다)\.(?=\S)", t)
    out = []
    for p in parts:
        p = re.sub(r"^(?:[가-하]\.|\(\d+\)|\d+\)|[①-⑳]|[-·•▶■□○●]|\d+\.)\s*", "", p.strip())
        p = HEAD_RX.sub("", p).strip()
        if 15 <= len(p) <= 260:
            out.append(p if p.endswith(".") else p + ".")
    return out


def overview(seg: str) -> str | None:
    """「사업의 개요」 본문에서 회사가 하는 일을 말하는 문장 2~3개 (표·안내 문구 빼고). 공시 문장 그대로."""
    seg = re.sub(r"(?is)<IMG[^>]*>.*?</IMG>|<IMAGE[^>]*>.*?</IMAGE>|<IMG-CAPTION[^>]*>.*?</IMG-CAPTION>", " ", seg)  # 그림·그림 설명
    body = FN.text(re.sub(r"(?is)<TABLE[^>]*>.*?</TABLE>", " ", seg))
    sents = [s for s in _sentences(body) if not SKIP_SENT.search(s)]
    pick = [s for s in sents if SUBJECT.search(s) and VERB.search(s)]
    if not pick:
        pick = sents[:2]
    out = ""
    for s in pick:
        if len(out) + len(s) > MAX_TEXT and out:
            break
        out = (out + " " + s).strip()
    return out[:MAX_TEXT] or None


NAME_COL = re.compile(r"품\s*목|주요\s*제품|제품\s*명|제\s*품|상\s*품|서비스|주요\s*상표|사업\s*부문|부\s*문|구\s*분")
SHARE_COL = re.compile(r"비\s*율|비\s*중|%")
NAME_PREF = [re.compile(r"품\s*목|주요\s*제품|제품\s*명|제\s*품|상\s*품|서비스"), re.compile(r"사업\s*부문|부\s*문|구\s*분")]
ROW_SKIP = re.compile(r"합\s*계|소\s*계|^계$|^총계|내부\s*거래|연결\s*조정|조정|제거|기\s*타$|^기타|상계|단위")


def products(seg: str) -> list[list]:
    """「주요 제품 및 서비스」 첫 표에서 [제품(부문) 이름, 매출 비율 %] 상위 5개. 비율 칸이 없으면 빈 목록."""
    for m in re.finditer(r"(?is)<TABLE[^>]*>.*?</TABLE>", seg):
        g, head_n = FN.grid(m.group(0))
        if len(g) < head_n + 1:
            continue
        labels = FN._col_labels(g, head_n) if head_n else [re.sub(r"\s+", "", c) for c in g[0]]
        share = [i for i, l in enumerate(labels) if SHARE_COL.search(l)]
        if not share:
            continue
        name = next((i for rx in NAME_PREF for i, l in enumerate(labels) if rx.search(l) and i not in share), None)
        if name is None:
            continue
        rows, seen = [], set()
        for r in g[max(head_n, 1):]:
            if len(r) <= max(name, share[-1]):
                continue
            nm = re.sub(r"\s+", " ", r[name]).strip()
            v = None
            for i in share:  # 첫 비율 칸(당기)
                x = FN._num(r[i].replace("%", ""))
                if x is not None:
                    v = x
                    break
            if re.search(r"합\s*계|소\s*계|총\s*계", " ".join(r)) or nm in ("-", "—", "–"):  # 합계 줄은 이름 칸이 '-'일 때가 많음
                continue
            if len(nm) > 40:  # 'TV, 모니터, 냉장고, 세탁기, … 등'처럼 긴 품목 목록은 앞부분만
                nm = nm[:38].rstrip(" ,·") + "…"
            if not nm or v is None or ROW_SKIP.search(nm) or FN._num(nm) is not None or not 0 < v <= 100:
                continue
            if nm in seen:
                continue
            seen.add(nm)
            rows.append([nm, round(v, 1)])
        if rows and 20 <= sum(v for _, v in rows) <= 130:  # 합이 너무 작으면 다른 표(자회사 목록 등)를 읽은 것
            return sorted(rows, key=lambda x: -x[1])[:5]
    return []


def business(doc: str) -> dict | None:
    """원문 → {t: 개요 발췌, p: [[제품, %], …]} (못 찾으면 None)"""
    secs = _sections(doc)
    ov = next(((a, b) for a, b, t in secs if _T_OVERVIEW.match(t)), None)
    pr = next(((a, b) for a, b, t in secs if _T_PRODUCTS.match(t)), None)
    t = overview(doc[ov[0]:ov[1]]) if ov else None
    p = products(doc[pr[0]:pr[1]]) if pr else []
    if not t and not p:
        return None
    return {k: v for k, v in {"t": t, "p": p}.items() if v}
