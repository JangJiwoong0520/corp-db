"""1회용 점검: 금융위원회_기업기본정보 응답에 상장일 칸이 있는지 확인 (공개 회사 정보만 출력, 키는 출력하지 않음)."""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
from corpinfo import API  # noqa: E402
from gokr import fetch  # noqa: E402

key = urllib.parse.unquote(os.environ["DATA_GO_KR_KEY"].strip())
for crno in [c for c in os.environ.get("CRNOS", "").split(",") if c]:
    q = urllib.parse.urlencode({"ServiceKey": key, "resultType": "json", "crno": crno, "numOfRows": 10, "pageNo": 1})
    data = json.loads(fetch(f"{API}?{q}", timeout=60, tries=2))
    items = (((data.get("response") or {}).get("body") or {}).get("items") or {}).get("item") or []
    items = items if isinstance(items, list) else [items]
    print(f"\n##### {crno} 결과 {len(items)}건 코드 {data.get('response', {}).get('header', {}).get('resultCode')}")
    for it in items:
        print("  칸:", sorted(it))
        print("  값:", {k: v for k, v in it.items() if k.endswith("Dt") or k.endswith("Dtm") or k in ("corpNm", "corpRegMrktDcdNm", "basDt")})
