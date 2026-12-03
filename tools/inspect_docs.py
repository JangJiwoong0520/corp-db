"""1회용 점검: 공시 원문 구조와 보호예수 API 응답 확인 (결과는 Actions 산출물로만, 키는 출력하지 않음)."""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import sys
import urllib.parse
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
from dart import Dart  # noqa: E402
from gokr import PortalError, fetch  # noqa: E402
import parse as P  # noqa: E402
from parse import html_text  # noqa: E402

OUT = Path("inspect")
KEYS = [k for k in os.environ.get("KEYS", "수요예측,상장예정,매매개시,상장일,의무보유,유통가능,확약,벤처").split(",") if k]
MARKS = [k for k in os.environ.get("MARKS", "").split(",") if k]


def docs(rcepts: list[str]) -> None:
    d = Dart(os.environ["DART_API_KEY"], 100)
    if os.environ.get("PARSE_ONLY"):
        for rc in rcepts:
            t = d.document_text(rc)
            print(f"\n##### PARSE {rc}")
            for fn in (P.demand_dates, P.lockup_table, P.lockup_timeline, P.inst_commit):
                try:
                    print(" ", fn.__name__, fn(t))
                except Exception as e:  # noqa: BLE001
                    print(" ", fn.__name__, "ERROR", type(e).__name__, e)
            print("  listing_date", P.listing_date(t, None))
        return
    for rc in rcepts:
        raw = d._raw("document.xml", {"rcept_no": rc})
        folder = OUT / rc
        folder.mkdir(parents=True, exist_ok=True)
        if not raw.startswith(b"PK"):
            (folder / "error.txt").write_text(raw[:300].decode("utf-8", "replace"))
            continue
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            listing = []
            for name in zf.namelist():
                data = zf.read(name)
                for enc in ("utf-8", "euc-kr", "cp949"):
                    try:
                        s = data.decode(enc)
                        break
                    except UnicodeDecodeError:
                        continue
                listing.append(f"{name}\t{len(data)}")
                (folder / (name + ".raw.xml")).write_text(s)
                t = html_text(s)
                (folder / (name + ".txt")).write_text(t)
                flat = re.sub(r"\s+", " ", t)
                print(f"\n##### {rc} / {name} ({len(data):,} bytes, 글자 {len(flat):,})")
                for k in KEYS:
                    hits = list(re.finditer(re.escape(k), flat))
                    print(f"--- [{k}] {len(hits)}건")
                    for m in hits[: int(os.environ.get("MAXHITS", "12"))]:
                        print("  >", flat[max(0, m.start() - int(os.environ.get("BEFORE", "150"))): m.end() + int(os.environ.get("AFTER", "350"))])
                for mark in MARKS:  # 표시 문구 뒤 첫 표를 칸 단위로
                    for mm in list(re.finditer(re.escape(mark), s))[:2]:
                        tb = re.search(r"(?is)<TABLE.*?</TABLE>", s[mm.end(): mm.end() + 400000])
                        if not tb:
                            continue
                        print(f"--- TABLE after [{mark}]")
                        for tr in re.findall(r"(?is)<TR.*?</TR>", tb.group(0))[:40]:
                            cells = [re.sub(r"\s+", " ", html_text(c)).strip() for c in re.findall(r"(?is)<T[DH][^>]*>.*?</T[DH]>", tr)]
                            print("   |", " | ".join(cells))
                # 보호예수 후보 표(유통가능 + 매각제한/의무보유) 전부: 처음 4줄·마지막 2줄
                cands = [t for t in re.findall(r"(?is)<TABLE.*?</TABLE>", s) if "유통가능" in html_text(t[:6000]) and ("매각제한" in html_text(t[:6000]) or "의무보유" in html_text(t[:6000]))]
                print(f"--- 후보 표 {len(cands)}개")
                for i, t in enumerate(cands):
                    trs = re.findall(r"(?is)<TR.*?</TR>", t)
                    tags = sorted(set(re.findall(r"(?i)<(T[A-Z])[ >]", t)))
                    print(f"  [표 {i}] 줄 {len(trs)} 태그 {tags}")
                    for tr in trs[:4] + trs[-2:]:
                        cells = [re.sub(r"\s+", " ", html_text(c)).strip() for c in re.findall(r"(?is)<T[DHE][^>]*>.*?</T[DHE]>", tr)]
                        print("     |", " | ".join(cells)[:300])
            print("FILES", rc, listing)


def lockups(crnos: list[str]) -> None:
    key = os.environ.get("DATA_GO_KR_KEY", "")
    base = "https://apis.data.go.kr/1160100/GetStocIssuInfoService_V3/"
    today = dt.date.today()
    for crno in crnos:
        for op in ("getLockUpRetuInfo_V3", "getItemBasiInfo_V3"):
            res = {}
            for back in (1, 3, 7, 30, 90, 180, 365):
                bas = (today - dt.timedelta(days=back)).strftime("%Y%m%d")
                q = urllib.parse.urlencode({"serviceKey": key, "pageNo": 1, "numOfRows": 100, "resultType": "json", "basDt": bas, "crno": crno})
                try:
                    res[bas] = json.loads(fetch(base + op + "?" + q, tries=2))
                except (PortalError, ValueError) as e:
                    res[bas] = {"error": str(e)}
            # basDt 없이(필수라 오류 예상)도 한 번
            q = urllib.parse.urlencode({"serviceKey": key, "pageNo": 1, "numOfRows": 100, "resultType": "json", "crno": crno})
            try:
                res["no_basDt"] = json.loads(fetch(base + op + "?" + q, tries=1))
            except (PortalError, ValueError) as e:
                res["no_basDt"] = {"error": str(e)}
            print(f"\n##### API {op} crno={crno}")
            for bas, v in res.items():
                print(" ", bas, json.dumps(v, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    docs([x for x in os.environ.get("RCEPTS", "").split(",") if x.strip()])
    lockups([x for x in os.environ.get("CRNOS", "").split(",") if x.strip()])
    print("점검 파일 수:", sum(1 for _ in OUT.rglob("*")))
