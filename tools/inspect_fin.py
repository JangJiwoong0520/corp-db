"""(임시 점검용) 사업보고서·분기보고서에서 금융상품 키워드가 있는 표와 문장만 잘라 tmp/frags/ 에 저장.

공개 공시 원문 조각만 저장한다. 키는 출력하지 않는다. 점검이 끝나면 이 브랜치를 지운다.
"""
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collector"))
import parse as P  # noqa: E402
from dart import Dart, DartError  # noqa: E402

MAIN = r"E\s*L\s*S|E\s*L\s*B|D\s*L\s*S|D\s*L\s*B|주가\s*연계|파생\s*결합|I\s*M\s*A|종합\s*(?:금융)?\s*투자\s*계좌|발행\s*어음"
REF = r"R\s*P|환매\s*조건부|M\s*M\s*F|M\s*M\s*W|C\s*M\s*A|랩\s*어카운트|W\s*R\s*A\s*P|금전\s*신탁|신탁"
KW = re.compile(rf"(?<![A-Za-z])(?:{MAIN}|{REF})(?![A-Za-z0-9])", re.I)
CTX = re.compile(r"미사용\s*자금|운용\s*내역")
ROOT = os.path.join(os.path.dirname(__file__), "..")


def pick() -> list[dict]:
    rows = json.load(open(os.path.join(ROOT, "data", "listed.json")))
    ok = [r for r in rows if r.get("reg") in ("서울", "경기") and r.get("m") in ("Y", "K")
          and not str(r.get("ind_code") or "").startswith(("64", "65", "66")) and "스팩" not in r["n"]
          and r.get("ta") and r.get("cash") is not None]
    ok.sort(key=lambda r: -(r["cash"] / r["ta"]))
    rnd = random.Random(20261206)
    first = rnd.sample(ok[:150], 26)
    rest = [r for r in ok if r not in first]
    first += rnd.sample(rest, 14)
    more = rnd.sample([r for r in ok[:400] if r not in first], 40)
    return first + more


def frags(doc: str) -> dict:
    out = []
    for m in re.finditer(r"(?is)<TABLE[^>]*>.*?</TABLE>", doc):
        tb = m.group(0)
        pre = doc[max(0, m.start() - 1500):m.start()]
        if KW.search(P.html_text(tb)) or CTX.search(P.html_text(pre)[-300:]):
            out.append({"pre": pre, "table": tb[:60000]})
        if len(out) >= 40:
            break
    flat = P.html_text(re.sub(r"(?is)<TABLE[^>]*>.*?</TABLE>", " [표] ", doc))
    sents = [flat[max(0, k.start() - 300):k.end() + 300] for k in KW.finditer(flat)][:30]
    return {"frags": out, "sents": sents}


def main() -> None:
    d = Dart(os.environ["DART_API_KEY"], int(os.environ.get("DART_DAILY_BUDGET", "300")))
    os.makedirs(os.path.join(ROOT, "insp", "frags"), exist_ok=True)
    n = 0
    for r in pick():
        try:
            lst = d.rows("list.json", corp_code=r["c"], bgn_de="20260101", end_de="20261206",
                         pblntf_ty="A", page_count=20)
        except DartError as e:
            print(f"- 목록 오류 {e}")
            continue
        annual = sorted([x for x in lst if x.get("report_nm", "").find("사업보고서") >= 0], key=lambda x: x["rcept_no"])
        quarter = sorted([x for x in lst if re.search(r"분기보고서|반기보고서", x.get("report_nm", ""))], key=lambda x: x["rcept_no"])
        for rep in ([annual[-1]] if annual else []) + ([quarter[-1]] if quarter else []):
            try:
                doc = d.document_text(rep["rcept_no"])
            except DartError as e:
                print(f"- 원문 오류 {e}")
                continue
            rec = {"c": r["c"], "n": r["n"], "s": r["s"], "rcept_no": rep["rcept_no"], "report_nm": rep["report_nm"],
                   "size": len(doc), **frags(doc)}
            with open(os.path.join(ROOT, "insp", "frags", f"{r['c']}_{rep['rcept_no']}.json"), "w") as f:
                json.dump(rec, f, ensure_ascii=False)
            n += 1
    print(f"저장 {n}건, DART 호출 {d.calls}회")


if __name__ == "__main__":
    main()
