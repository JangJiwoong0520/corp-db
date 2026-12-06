"""(임시 점검용) 정기보고서 원문의 목차 제목(TITLE)과, 금융상품 표가 어느 절(연결/별도)에 있는지 출력.

공개 공시 원문 조각만 출력한다. 키는 출력하지 않는다. 점검이 끝나면 이 브랜치를 지운다.
"""
import io
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collector"))
import fin as FN  # noqa: E402
from dart import Dart  # noqa: E402

DOCS = ["20261116001437", "20261130001517", "20261116001883", "20261116001915", "20260312001224", "20260706000276", "20261116001529"]


def main() -> None:
    d = Dart(os.environ["DART_API_KEY"], 50)
    for rc in DOCS:
        raw = d._raw("document.xml", {"rcept_no": rc})
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = zf.namelist()
            sizes = {n: zf.getinfo(n).file_size for n in names}
            main_name = sorted(names, key=lambda n: ("_" in n.rsplit("/", 1)[-1], -sizes[n]))[0]
            doc = zf.read(main_name).decode("utf-8", "replace")
        print(f"\n■ {rc} 파일 {[(n, sizes[n] // 1000) for n in names]} 본문 {main_name}")
        marks = FN.sections(doc)
        fin_titles = [t[:40] for p, md, t in marks if "금융업" in t or re.search(r"보험업|증권업|여신|은행업|투자매매", t)]
        print("  금융업 관련 제목:", len(fin_titles), fin_titles[:6])
        print("  II 사업의 내용 하위:", [t[:30] for p, md, t in marks if re.match(r"^\d+\.", t)][:0])
        print("  구역 표시:", [(p, md, t[:20]) for p, md, t in marks if re.search(r"재무제표|자금의|^[IVX]+\.", t)][:14])
        print("  scan:", {k: (v["cur"], v["prior"]) for k, v in FN.compact(FN.scan(doc))["it"].items()})
        for m in re.finditer(r"(?is)<TABLE[^>]*>.*?</TABLE>", doc):
            pre = doc[max(0, m.start() - 1500):m.start()]
            items = FN.table_items(pre, m.group(0))
            if not items:
                continue
            last = next(((md, t) for p, md, t in reversed(marks) if p < m.start()), (None, ""))
            print(f"  · @{m.start():,} 구역 {last[0]} 읽음 {FN._allowed(marks, m.start())} 절「{last[1][:30]}」 제목「{FN.title(pre)[-50:]}」")
            for it in items[:2]:
                print(f"      {it['k']} | {it['label'][:60]} | {it['cur']} | {it['prior']}")


if __name__ == "__main__":
    main()
