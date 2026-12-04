"""업종명·상장일: 공공데이터포털 금융위원회_기업기본정보 getCorpOutline_V2 (이용허락범위: 제한 없음, 2026-11-14 확인).

요청: ServiceKey, resultType=json, crno(법인등록번호 13자리)
응답 item.sicNm(표준산업분류명), enpXchgLstgDt(코스피)·enpKosdaqLstgDt(코스닥)·enpKrxLstgDt(KRX) 상장일 'YY/MM/DD'
(상장일 칸은 2026-12-04 실제 응답으로 확인. 기간별로 여러 건이 오므로 lastOpegDt가 최근인 것부터 씀)
"""

from __future__ import annotations

import json
import time
import urllib.parse

import parse as P
from gokr import PortalError, fetch

API = "https://apis.data.go.kr/1160100/service/GetCorpBasicInfoService_V2/getCorpOutline_V2"


class CorpInfoError(Exception):
    pass


class CorpInfo:
    def __init__(self, key: str):
        self.key = urllib.parse.unquote(key.strip())
        self.calls = 0

    def industry(self, crno: str) -> str | None:
        return (self.outline(crno) or {}).get("ind")

    def outline(self, crno: str) -> dict | None:
        """{'ind': 표준산업분류명, 'lds': {'Y'|'K'|'X': 'YYYY-MM-DD'}}"""
        crno = "".join(ch for ch in crno or "" if ch.isdigit())
        if len(crno) != 13:
            return None
        q = urllib.parse.urlencode({"ServiceKey": self.key, "resultType": "json", "crno": crno, "numOfRows": 10, "pageNo": 1})
        self.calls += 1
        try:
            raw = fetch(f"{API}?{q}", timeout=60, tries=2)
        except PortalError as e:
            raise CorpInfoError(str(e)) from None
        finally:
            time.sleep(0.1)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise CorpInfoError("응답을 읽지 못함 (인증키·활용신청 확인)") from None
        res = data.get("response", {})
        if res.get("header", {}).get("resultCode") != "00":
            raise CorpInfoError(f"결과 코드 {res.get('header', {}).get('resultCode')}")
        items = ((res.get("body") or {}).get("items") or {}).get("item") or []
        items = items if isinstance(items, list) else [items]
        items.sort(key=lambda i: str(i.get("lastOpegDt") or ""), reverse=True)
        ind = next(((i.get("sicNm") or "").strip() for i in items if (i.get("sicNm") or "").strip()), None)
        lds = next((d for d in (P.listing_dates(i) for i in items) if d), {})
        return {"ind": ind, "lds": lds}
