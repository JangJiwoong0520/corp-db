"""(임시 점검용) 사업보고서 주석에서 금융상품 키워드가 어떻게 적혀 있는지 원문 조각을 출력.

공개 공시 원문만 출력한다. 키는 출력하지 않는다. 점검이 끝나면 이 파일과 워크플로를 지운다.
"""
import datetime as dt
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collector"))
import parse as P  # noqa: E402
from dart import Dart, DartError  # noqa: E402

MAIN = r"E\s*L\s*S|E\s*L\s*B|D\s*L\s*S|D\s*L\s*B|주가\s*연계|파생\s*결합|I\s*M\s*A|종합\s*(?:금융)?\s*투자\s*계좌|발행\s*어음"
REF = r"R\s*P|환매\s*조건부|M\s*M\s*F|M\s*M\s*W|C\s*M\s*A|랩\s*어카운트|W\s*R\s*A\s*P|특정\s*금전\s*신탁|신탁"
KW_MAIN = re.compile(rf"(?<![A-Za-z가-힣])(?:{MAIN})(?![A-Za-z])", re.I)
KW_REF = re.compile(rf"(?<![A-Za-z])(?:{REF})(?![A-Za-z])", re.I)


def pick(n_top: int, n_rand: int) -> list[dict]:
    rows = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "listed.json")))
    ok = [r for r in rows if r.get("reg") in ("서울", "경기") and r.get("m") in ("Y", "K")
          and not str(r.get("ind_code") or "").startswith(("64", "65", "66")) and "스팩" not in r["n"]
          and r.get("ta") and r.get("cash") is not None]
    ok.sort(key=lambda r: -(r["cash"] / r["ta"]))
    top = ok[:150]
    rnd = random.Random(20261206)
    a = rnd.sample(top, n_top)
    rest = [r for r in ok if r not in a]
    return a + rnd.sample(rest, n_rand)


def tables(doc: str):
    for m in re.finditer(r"(?is)<TABLE[^>]*>.*?</TABLE>", doc):
        yield m.start(), m.group(0)


def show(doc: str, rx, limit: int) -> list[str]:
    out = []
    seen = set()
    for pos, tb in tables(doc):
        trs = re.findall(r"(?is)<TR[^>]*>.*?</TR>", tb)
        hit = [i for i, tr in enumerate(trs) if rx.search(P.html_text(tr))]
        if not hit:
            continue
        before = P.html_text(doc[max(0, pos - 600):pos])[-160:]
        head = " | ".join(P._cells(trs[0]))[:220]
        lines = [f"    ▶ 표 앞: …{before.strip()}", f"      머리: {head}"]
        for i in hit[:6]:
            lines.append("      행: " + " | ".join(P._cells(trs[i]))[:260])
        key = "\n".join(lines[1:])
        if key in seen:
            continue
        seen.add(key)
        out.append("\n".join(lines))
        if len(out) >= limit:
            break
    flat = P.html_text(re.sub(r"(?is)<TABLE[^>]*>.*?</TABLE>", " [표] ", doc))
    n = 0
    for m in rx.finditer(flat):
        out.append("    ▷ 문장: …" + flat[max(0, m.start() - 140):m.end() + 140].strip() + "…")
        n += 1
        if n >= 3:
            break
    return out


def main() -> None:
    d = Dart(os.environ["DART_API_KEY"], int(os.environ.get("DART_DAILY_BUDGET", "300")))
    sample = pick(26, 14)
    stats = {"docs": 0, "main": 0, "ref": 0}
    for r in sample:
        try:
            lst = d.rows("list.json", corp_code=r["c"], bgn_de="20260101", end_de="20261206",
                         pblntf_detail_ty="A001", page_count=10)
        except DartError as e:
            print(f"- {r['n']}: 목록 오류 {e}")
            continue
        lst = [x for x in lst if "사업보고서" in x.get("report_nm", "")]
        if not lst:
            print(f"- {r['n']}: 2025 사업보고서 없음")
            continue
        rep = sorted(lst, key=lambda x: x["rcept_no"])[-1]
        try:
            doc = d.document_text(rep["rcept_no"])
        except DartError as e:
            print(f"- {r['n']}: 원문 오류 {e}")
            continue
        stats["docs"] += 1
        flat = P.html_text(doc)
        mk = sorted({re.sub(r"\s+", "", m.group(0)).upper() for m in KW_MAIN.finditer(flat)})
        rk = sorted({re.sub(r"\s+", "", m.group(0)).upper() for m in KW_REF.finditer(flat)})
        stats["main"] += bool(mk)
        stats["ref"] += bool(rk)
        print(f"\n■ {r['n']} ({r['s']}, {r['reg']}, 현금 {r['cash']:,}억 / 자산 {r['ta']:,}억) "
              f"{rep['report_nm']} {rep['rcept_no']} 원문 {len(doc)//1000:,}KB")
        print(f"  주 키워드: {mk or '-'} / 참고 키워드: {rk or '-'}")
        if mk:
            for s in show(doc, KW_MAIN, 5):
                print(s)
        elif rk:
            for s in show(doc, KW_REF, 2):
                print(s)
    print(f"\n합계: 원문 {stats['docs']}건, 주 키워드 있음 {stats['main']}곳, 참고 키워드 있음 {stats['ref']}곳, DART 호출 {d.calls}회")


if __name__ == "__main__":
    main()
