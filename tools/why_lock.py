"""1회용 점검: 지난 공모 판정이 왜 'no'인지 확인 (공개 공시만 로그에 출력, 키는 출력하지 않음)."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import parse as P  # noqa: E402
from dart import Dart  # noqa: E402

st = json.loads(Path("data/lockup_state.json").read_text())
d = Dart(os.environ["DART_API_KEY"], 400)
for code in [c for c in os.environ.get("CODES", "").split(",") if c]:
    cand = st["cand"].get(code, {})
    first = cand.get("first", "20231001")
    res = d.get("list.json", corp_code=code, bgn_de=first, pblntf_ty="C", page_count=100)
    got = res.get("list") or []
    print(f"\n##### {cand.get('n')} {code} first={first} status={res.get('status')} total={res.get('total_count')} pages={res.get('total_page')}")
    for r in sorted(got, key=lambda r: r["rcept_dt"])[:int(os.environ.get("MAXROWS", "40"))]:
        print("  ", r["rcept_dt"], r["report_nm"], r["rcept_no"])
    reps = sorted([r["rcept_dt"], r["report_nm"], r["rcept_no"]] for r in got)
    regs = [x for x in reps if P.is_equity_registration(x[1])]
    first_reg = regs[0][0] if regs else first
    results = [x for x in reps if "증권발행실적보고서" in x[1] and "합병" not in x[1] and x[0] >= first_reg]
    if not results:
        print("  -> 실적보고서 없음")
        continue
    text = d.document_text(results[0][2])
    flat = P._flat(text)
    print("  -> 실적보고서", results[0], "글자", len(flat), "판정", P.is_ipo_results(text))
    for k in [k for k in os.environ.get("KEYS", "매매개시일,신규상장,수요예측,구주주,상장일").split(",") if k]:
        hits = list(re.finditer(re.escape(k), flat))
        print(f"   [{k}] {len(hits)}건")
        for m in hits[: int(os.environ.get("MAXHITS", "2"))]:
            print("     >", flat[max(0, m.start() - 60): m.end() + int(os.environ.get("AFTER", "120"))])
print("DART 호출", d.calls)
