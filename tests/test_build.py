"""가상 DART로 전체 흐름 확인 (네트워크 사용 안 함, 가상 회사만)."""

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))

import build  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dart import BudgetExceeded  # noqa: E402

TODAY = dt.date(2026, 11, 17)


class FakeDart:
    def __init__(self, n=1200, budget=10**6):
        self.calls = 0
        self.budget = budget
        self.n = n

    def tick(self):
        self.calls += 1
        if self.calls > self.budget:
            raise BudgetExceeded()

    def search(self, a, b, **p):
        self.tick()
        if p.get("pblntf_ty") == "A":
            if p.get("corp_cls") != "K":
                return []
            return [{"corp_code": f"9{i:07d}", "corp_name": f"가상기업{i}", "stock_code": f"{i:06d}", "corp_cls": "K",
                     "report_nm": "분기보고서 (2026.09)" if i == 7 else "사업보고서 (2025.12)", "rcept_dt": "20261114", "rcept_no": f"2026111400{i:04d}"} for i in range(self.n)]
        if p.get("pblntf_ty") == "B":
            return [{"rcept_no": "20260101000001", "corp_code": "90000001", "rcept_dt": "20260101", "report_nm": "주요사항보고서(전환사채권발행결정)"}]
        if p.get("pblntf_ty") == "C" and p.get("corp_cls") in ("Y", "K"):  # 지난 3년 상장사 증권신고서
            return [{"corp_code": "90000002", "corp_name": "가상기업2", "rcept_dt": "20250301", "report_nm": "증권신고서(지분증권)"},
                    {"corp_code": "90000003", "corp_name": "가상기업3", "rcept_dt": "20250401", "report_nm": "증권신고서(지분증권)"},
                    {"corp_code": "90000004", "corp_name": "가상스팩", "rcept_dt": "20250401", "report_nm": "증권신고서(지분증권)"}] if p["corp_cls"] == "K" else []
        if p.get("pblntf_ty") == "C":
            return [
                {"corp_code": "80000001", "corp_name": "가상공모", "rcept_dt": "20261101", "report_nm": "증권신고서(지분증권)"},
                {"corp_code": "80000002", "corp_name": "가상캐피탈", "rcept_dt": "20261101", "report_nm": "[기재정정]일괄신고서"},
                {"corp_code": "80000003", "corp_name": "가상증권사", "rcept_dt": "20261102", "report_nm": "투자설명서"},
            ]
        return []

    def rows(self, path, **p):
        self.tick()
        if path == "fnlttMultiAcnt.json":
            codes = [c for c in p["corp_code"].split(",") if (c != "90000007") == (p["reprt_code"] == "11011")]
            return [{"stock_code": f"{int(c[1:]):06d}", "fs_div": "CFS", "account_nm": "매출액", "thstrm_amount": "10000000000"} for c in codes]
        if path == "hyslrSttus.json" and p["corp_code"] == "90000007" and p["reprt_code"] == "11011":
            return []  # 신규상장: 사업보고서 없음
        if path == "hyslrSttus.json":
            return [{"nm": "홍가상", "relate": "본인", "stock_knd": "보통주", "trmend_posesn_stock_qota_rt": "40"}]
        if path == "exctvSttus.json":
            return [{"ofcps": "대표이사", "birth_ym": "1960년 01월"}]
        if path == "cvbdIsDecsn.json":
            return [{"rcept_no": "20260101000001", "bd_fta": "5,000,000,000"}]
        if path == "list.json" and p.get("corp_code") in ("90000002", "90000003"):
            k = p["corp_code"][-1]
            pre = [{"rcept_dt": "20250305", "report_nm": "증권발행실적보고서", "rcept_no": "p2"}] if k == "2" else []
            return [{"rcept_dt": "20250301", "report_nm": "증권신고서(지분증권)", "rcept_no": f"m{k}"}, *pre,
                    {"rcept_dt": "20250320", "report_nm": "증권발행실적보고서", "rcept_no": f"r{k}"}]
        if path == "list.json":
            return [{"rcept_dt": "20261101", "report_nm": "증권신고서(지분증권)", "rcept_no": "20261101000009"}]
        return []

    def document_text(self, rcept_no):
        self.tick()
        from fixtures_ipo import PROSPECTUS, RESULTS, RESULTS_PLAIN
        if rcept_no == "p2":
            from fixtures_ipo import PRE_IPO_RESULTS
            return PRE_IPO_RESULTS  # 비상장 때 공모 → 건너뛰고 다음 실적보고서
        if rcept_no == "r2":
            return RESULTS_PLAIN  # 실제처럼 '수요예측' 낱말 없는 IPO 실적보고서
        if rcept_no == "z":
            return RESULTS
        if rcept_no == "r3":
            from fixtures_ipo import RIGHTS_RESULTS
            return RIGHTS_RESULTS
        return PROSPECTUS + "<td>상장예정일</td><td>2026년 12월 3일</td>"

    def get(self, path, **p):
        self.tick()
        if path == "company.json":
            return {"ceo_nm": "김가상", "corp_cls": "E" if p["corp_code"].startswith("8") and p["corp_code"] != "80000005" else "K", "adres": "서울특별시 가상구", "jurir_no": "1101110000000",
                    "hm_url": "www.gasang.example", "ir_url": "", "phn_no": "02-000-0000"}
        if path == "estkRs.json":
            return {"group": [
                {"title": "일반사항", "list": [{"sbd": "2026년 11월 20일 ~ 2026년 11월 21일", "pymd": "2026년 11월 25일"}]},
                {"title": "증권의종류", "list": [{"slprc": "10,000", "slta": "20,000,000,000"}]},
                {"title": "인수인정보", "list": [{"actsen": "대표주관회사", "actnmn": "가상증권"}]},
            ]}
        return {}


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        build.DATA = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_run(self):
        b = build.Builder(FakeDart(), None, TODAY)
        # 예전 기준으로 들어온 공모주 아닌 기록은 정리돼야 함
        b.ipo["80000009"] = {"n": "가상카드", "reports": [["20261101", "투자설명서", "x"]], "sbd": ["2026-11-01"], "_upd": "2026-11-17"}
        # 이미 상장해서 비상장 검색에서 빠진 회사 → 기업개황으로 상장 반영
        b.ipo["80000005"] = {"n": "가상상장", "first": "20261001", "reports": [["20261001", "증권신고서(지분증권)", "y"], ["20261110", "증권발행실적보고서", "z"]],
                             "sbd": ["2026-11-05", "2026-11-06"], "pymd": "2026-11-10", "_upd": "2026-11-12"}
        for step in (b.universe, b.financials, b.scan_events, b.scan_ipo, b.details):
            step()
        b.save_all()
        b.outputs()
        listed = build.load("listed.json", [])
        self.assertEqual(len(listed), 1200)
        one = next(r for r in listed if r["c"] == "90000001")
        self.assertEqual(one["rev"], 100)
        self.assertEqual(one["age"], 66)
        self.assertEqual(one["mhr"], 40)
        self.assertEqual(one["mz"], [1, 50, "20260101"])
        self.assertTrue(all(not k.startswith("_") for r in listed for k in r))
        new = next(r for r in listed if r["c"] == "90000007")  # 분기보고서로 보완
        self.assertEqual(new["rev"], 100)
        self.assertEqual(new["fyl"], "2026 3분기 보고서 · 손익 누적")
        self.assertEqual(new["perl"], "2026 3분기 보고서")
        self.assertEqual(new["mhr"], 40)
        self.assertEqual(new["lr"][2], "20261114000007")
        ipo = build.load("ipo.json", [])
        self.assertEqual(sorted(r["n"] for r in ipo), ["가상공모", "가상상장"])  # 일괄신고서 회사는 제외
        ipo = [r for r in ipo if r["n"] == "가상공모"] + [r for r in ipo if r["n"] != "가상공모"]
        self.assertEqual(ipo[0]["stage"], "수요예측")
        self.assertEqual(ipo[0]["lst"], "2026-12-03")
        self.assertEqual(ipo[0]["total"], 200)
        self.assertEqual(ipo[0]["lead"], ["가상증권"])
        self.assertEqual((ipo[0]["hm"], ipo[0]["ir"], ipo[0]["tel"]), ("http://www.gasang.example", None, "02-000-0000"))
        self.assertNotIn("80000009", b.ipo)
        listed_ipo = next(r for r in ipo if r["c"] == "80000005")
        self.assertEqual(listed_ipo["stage"], "상장")
        # 증권발행실적보고서의 상장일 + 투자설명서 보호예수 표 → 해제 예정일
        self.assertEqual(listed_ipo["lst"], "2026-12-03")
        self.assertEqual(listed_ipo["rel"][0], ["2026-12-18", "기관투자자 확약", "15일", 60000, None])
        self.assertIn(["2027-01-03", "벤처금융(VC)", "1개월", 500000, 5.0], listed_ipo["rel"])
        self.assertIn(["2029-12-03", "최대주주 등", "3년", 4000000, 40.0], listed_ipo["rel"])
        self.assertIsNone(listed_ipo["dem"])  # 수요예측이 청약 뒤로 읽히면 버림
        self.assertEqual(ipo[0]["dem"], ["2026-11-10", "2026-11-16"])
        self.assertEqual(one["tel"], "02-000-0000")

    def test_backfill_lockups(self):
        b = build.Builder(FakeDart(n=10), None, TODAY)
        for step in (b.universe, b.financials, b.scan_events, b.scan_ipo, b.details, b.backfill_lockups):
            step()
        cos = b.lock["cos"]
        self.assertEqual(cos["90000002"]["_st"], "ipo")  # 매매개시일·기업공개 있는 실적보고서
        self.assertEqual(cos["90000002"]["lst"], "2025-03-27")
        self.assertEqual(cos["90000003"]["_st"], "no")  # 구주주 배정 = 유상증자
        self.assertNotIn("90000004", b.lock["cand"])  # 스팩 제외
        self.assertEqual(b.lock["win"]["2023Q4"], "done")
        b.save_all()
        b.outputs()
        rows = build.load("lockups.json", [])
        one = next(r for r in rows if r["c"] == "90000002")
        self.assertEqual(one["src"], "past")
        self.assertTrue(all(x[0] >= "2026-10-17" for x in one["rel"]))  # 한 달 전 이후만
        self.assertIn(["2027-09-27", "최대주주 등", "2년 6개월", 100000, 1.0], one["rel"])
        # 다시 돌려도 확인 끝난 회사는 다시 부르지 않음
        calls = b.d.calls
        b.backfill_lockups()
        self.assertLess(b.d.calls - calls, 10)
        # 예전 규칙으로 'no'·'old'였던 회사는 한 번 다시 봄
        cos["90000002"] = {"_st": "no", "_chk": "2026-12-01"}
        b.backfill_lockups()
        self.assertEqual(cos["90000002"]["_st"], "ipo")
        cos["90000002"] = {"_st": "old", "_lv": 2}
        b.backfill_lockups()
        self.assertEqual((cos["90000002"]["_st"], cos["90000002"]["lst"]), ("ipo", "2025-03-27"))
        self.assertEqual(cos["90000003"]["_lv"], build.LOCK_VERSION)

    def test_holder_fix_for_old_records(self):
        b = build.Builder(FakeDart(n=1100), None, TODAY)
        for step in (b.universe, b.financials, b.scan_events, b.scan_ipo, b.details):
            step()
        rec = b.cos["90000005"]
        rec.update(mh="계", mhr=0.0)
        rec.pop("_mhv")
        b.details()
        self.assertEqual((rec["mh"], rec["mhr"]), ("홍가상", 40))
        self.assertFalse(b.needs_holder_fix(rec))

    def test_market_caps(self):
        class FakeCap:
            calls = 0
            def latest(self, today):
                return "20261119", {"000001": 5000}
        b = build.Builder(FakeDart(), None, TODAY)
        b.mc = FakeCap()
        b.universe(); b.market_caps(); b.outputs()
        one = next(r for r in build.load("listed.json", []) if r["c"] == "90000001")
        self.assertEqual(one["cap"], 5000)
        self.assertEqual(build.load("meta.json", {})["cap_date"], "20261119")

    def test_industry_for_finished_companies(self):
        class FakeCI:
            def outline(self, crno):
                return {"ind": "가상 제조업", "lds": {"K": "2026-06-01"}}
        b = build.Builder(FakeDart(n=1100), None, TODAY)
        for step in (b.universe, b.financials, b.scan_events, b.scan_ipo, b.details):
            step()
        calls = b.d.calls
        b.ci = FakeCI()
        b.details()  # 이미 다 수집된 회사도 업종 이름은 채워야 함
        self.assertEqual(b.cos["90000003"]["ind"], "가상 제조업")
        self.assertEqual(b.d.calls, calls)  # DART 호출은 추가로 하지 않음
        b.outputs()
        one = next(r for r in build.load("listed.json", []) if r["c"] == "90000003")
        self.assertEqual(one["ld"], "2026-06-01")
        self.assertNotIn("lds", one)  # 한 시장 날짜뿐이면 ld만
        # 예전 방식으로 주소 조각이 지역에 들어간 회사는 기업개황을 다시 받아 고침
        b.cos["90000003"]["reg"] = "Unit"
        self.assertTrue(b.company_due(b.cos["90000003"]))
        b.detail_one("90000003")
        self.assertEqual(b.cos["90000003"]["reg"], "서울")
        # 코스피로 이전상장해 새 응답엔 코스피 날짜만 와도 처음 상장일(코스닥)은 그대로
        FakeCI.outline = lambda self, crno: {"ind": "가상 제조업", "lds": {"Y": "2026-11-01"}}
        b.cos["90000003"]["_civ"] = 0
        b.detail_one("90000003")
        b.outputs()
        one = next(r for r in build.load("listed.json", []) if r["c"] == "90000003")
        self.assertEqual(one["ld"], "2026-06-01")
        self.assertEqual(one["lds"], {"K": "2026-06-01", "Y": "2026-11-01"})

    def test_budget_resume(self):
        b = build.Builder(FakeDart(budget=200), None, TODAY)
        with self.assertRaises(BudgetExceeded):
            for step in (b.universe, b.financials, b.scan_events, b.scan_ipo, b.details):
                step()
        b.save_all()
        b2 = build.Builder(FakeDart(), None, TODAY)  # 다음 날 이어서
        b2.details()
        done = sum(1 for v in b2.cos.values() if v.get("_per") == b2.fy)
        self.assertEqual(done, 1200)

    def test_fin_scan(self):
        from fixtures_fin import ANNUAL_DOC, QUARTER_DOC

        class FinDart(FakeDart):
            docs = {"q1": QUARTER_DOC, "a1": ANNUAL_DOC, "q2": "<P>내용 없음</P>"}

            def search(self, a, b, **p):
                if p.get("pblntf_detail_ty") == "A001":
                    self.tick()
                    return [{"corp_code": "90000001", "report_nm": "사업보고서 (2025.12)", "rcept_dt": "20260315", "rcept_no": "a1"}]
                return super().search(a, b, **p)

            def document_text(self, rc, main_only=False):
                self.tick()
                self.read = getattr(self, "read", []) + [rc]
                return self.docs[rc]

        b = build.Builder(FinDart(), None, TODAY)
        b.cos = {
            "90000001": {"n": "가상전자", "s": "000001", "m": "K", "reg": "서울", "ind_code": "264", "lr": ["20261114", "분기보고서 (2026.09)", "q1"]},
            "90000002": {"n": "가상해운", "s": "000002", "m": "K", "reg": "부산", "ind_code": "501", "lr": ["20261114", "분기보고서 (2026.09)", "x"]},
            "90000003": {"n": "가상캐피탈", "s": "000003", "m": "Y", "reg": "경기", "ind_code": "649", "lr": ["20261114", "분기보고서 (2026.09)", "x"]},
            "90000004": {"n": "가상스팩1호", "s": "000004", "m": "K", "reg": "서울", "ind_code": "649", "lr": ["20261114", "분기보고서 (2026.09)", "x"]},
        }
        b.scan_fin()
        self.assertEqual(b.fin_targets(), ["90000001"])  # 서울·경기, 금융업·스팩 제외
        self.assertEqual(sorted(b.d.read), ["a1", "q1"])
        b.outputs()
        one = next(r for r in build.load("listed.json", []) if r["c"] == "90000001")
        self.assertEqual(one["fk"]["ELB"], [30.5, "2026-09-30"])  # 최근 보고서(3분기) 값, 사업보고서(20.5)가 아님
        self.assertEqual(one["fk"]["발행어음"], [80.3, "2026-09-30"])
        self.assertNotIn("_fin", one)
        self.assertNotIn("_ar", one)
        fin = build.load("fin.json", {})
        self.assertEqual([x["rc"] for x in fin["90000001"]], ["q1", "a1"])  # 기준일 최근 먼저
        self.assertEqual(fin["90000001"][1]["base"], "2025-12-31")
        meta = build.load("meta.json", {})
        self.assertEqual((meta["fin_target"], meta["fin_left"], meta["fin_hit"]), (1, 0, 1))
        # 다시 돌려도 새 보고서가 없으면 원문을 다시 받지 않음
        b.d.read = []
        b.scan_fin()
        self.assertEqual(b.d.read, [])
        # 새 분기보고서가 나오면 그것만 읽고, 예전 분기 결과는 버림
        b.cos["90000001"]["lr"] = ["20270215", "분기보고서 (2026.12)", "q2"]
        b.scan_fin()
        self.assertEqual(b.d.read, ["q2"])
        self.assertEqual(set(b.cos["90000001"]["_fin"]["res"]), {"q2", "a1"})
        b.outputs()
        one = next(r for r in build.load("listed.json", []) if r["c"] == "90000001")
        self.assertEqual(one["fk"], {"ELB": [20.5, "2025-12-31"], "DLS": [9.9, "2025-12-31"]})  # 이제 사업보고서 값
        # 읽는 규칙이 바뀌면(버전) 예전 결과는 바로 숨기고 먼저 다시 읽음
        # 작은 규칙 수정(FIN_MINOR): 다시 읽는 동안에도 예전 결과는 계속 보여 줌
        b.cos["90000001"]["_fin"]["m"] = build.FIN_MINOR - 1
        b.fin_max = 0
        b.scan_fin()
        b.outputs()
        self.assertIn("fk", next(r for r in build.load("listed.json", []) if r["c"] == "90000001"))
        b.fin_max = None
        b.d.read = []
        b.scan_fin()
        self.assertEqual(sorted(b.d.read), ["a1", "q2"])
        self.assertEqual(b.cos["90000001"]["_fin"]["m"], build.FIN_MINOR)
        # 몇 년 전 보고서의 정정본을 최근에 내도 '최근 정기보고서'로 보지 않음
        b.cos["90000001"]["lr"] = ["20270301", "[기재정정]사업보고서 (2022.12)", "old"]
        self.assertEqual([x[2] for x in b.fin_reports(b.cos["90000001"])], ["a1"])
        self.assertLess(build.report_key(["20270301", "[기재정정]사업보고서 (2022.12)", "x"]), build.report_key(["20260315", "사업보고서 (2025.12)", "y"]))
        b.cos["90000001"]["lr"] = ["20270215", "분기보고서 (2026.12)", "q2"]
        b.cos["90000001"]["_fin"]["v"] = build.FIN_VERSION - 1
        b.fin_max = 0
        b.scan_fin()
        b.outputs()
        one = next(r for r in build.load("listed.json", []) if r["c"] == "90000001")
        self.assertNotIn("fk", one)
        self.assertNotIn("fs", one)
        b.fin_max = None
        b.d.read = []
        b.scan_fin()
        self.assertEqual(sorted(b.d.read), ["a1", "q2"])


if __name__ == "__main__":
    unittest.main()
