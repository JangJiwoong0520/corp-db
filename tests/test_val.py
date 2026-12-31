"""적정가치 계산 재료 (가상 회사·가상 숫자만)."""

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build  # noqa: E402
import val as VAL  # noqa: E402

B = 100_000_000  # 1억원


def row(sj, nm, cur, prev=None, prev2=None, aid="-표준계정코드 미사용-", ord_=0, **extra):
    f = lambda x: "" if x is None else f"{int(x * B):,}"
    return {"rcept_no": "20260310000001", "sj_div": sj, "account_nm": nm, "account_id": aid, "ord": str(ord_),
            "thstrm_amount": f(cur), "frmtrm_amount": f(prev), "bfefrmtrm_amount": f(prev2), **extra}


def annual_cfs():
    """가상 연결 재무제표 (DART 실제 순서: 자산총계 → 자산 → 자본 → 유동부채 → 부채총계 → 비유동부채), 표준계정ID 있는 행 + 이름만 있는 행"""
    return [
        row("BS", "자산총계", 3000, 2800, 2600, "ifrs-full_Assets", 1),
        row("BS", "현금및현금성자산", 120, 100, 90, "ifrs-full_CashAndCashEquivalents", 2),
        row("BS", "단기금융상품", 50, 40, None, ord_=3),
        row("BS", "단기대여금", 7, 7, 7, ord_=4),  # 자산 쪽 — 차입금 아님
        row("BS", "장기차입금 담보 예금", 9, 9, 9, ord_=5),  # 자산 부분의 '차입금' 낱말 — 차입금 아님
        row("BS", "자본총계", 1500, 1400, 1300, "ifrs-full_Equity", 6),
        row("BS", "지배기업 소유주지분", 1400, 1300, 1200, "ifrs-full_EquityAttributableToOwnersOfParent", 7),
        row("BS", "비지배지분", 100, 100, 100, ord_=8),
        row("BS", "부채와자본총계", 3000, 2800, 2600, "ifrs-full_EquityAndLiabilities", 9),
        row("BS", "유동부채", 600, 500, 400, "ifrs-full_CurrentLiabilities", 10),
        row("BS", "단기차입금", 200, 150, 100, "ifrs-full_ShortTermBorrowings", 11),
        row("BS", "유동성장기부채", 80, 60, 40, ord_=12),
        row("BS", "미지급이자", 3, 2, 1, ord_=13),
        row("BS", "리스부채", 30, 20, 10, ord_=14),
        row("BS", "부채총계", 1500, 1400, 1300, "ifrs-full_Liabilities", 15),
        row("BS", "비유동부채", 900, 900, 900, "ifrs-full_NoncurrentLiabilities", 16),
        row("BS", "사채", 300, 300, 0, ord_=17),
        row("BS", "사채할인발행차금", -2, -2, None, ord_=18),
        row("BS", "장기차입금", 400, 350, 300, ord_=19),
        row("IS", "당기순이익", 210, 180, 150, "ifrs-full_ProfitLoss", 20),
        row("IS", "지배기업의 소유주에게 귀속되는 당기순이익", 200, 170, 140, ord_=21),  # 이름으로만 찾는 경우
        row("IS", "비지배지분에 귀속되는 당기순이익", 10, 10, 10, ord_=22),
        row("CIS", "지배기업 소유주지분", 230, 160, 130, ord_=30),  # 총포괄손익 귀속 — 쓰면 안 됨
        row("CF", "감가상각비", 90, 80, 70, ord_=40),
        row("CF", "무형자산상각비", 10, 9, 8, ord_=41),
        row("CF", "대손상각비", 5, 5, 5, ord_=42),
        row("CF", "유형자산처분손실", 1, 1, 1, ord_=43),
    ]


class ValParseTest(unittest.TestCase):
    def test_balance_consolidated(self):
        b = VAL.balance(annual_cfs(), "thstrm_amount", True)
        self.assertEqual((b["eq"], b["eq_k"]), (1400.0, "지배주주지분"))
        self.assertEqual((b["cash"], b["stfi"], b["lease"]), (120.0, 50.0, 30.0))
        self.assertEqual(b["debt"], 980.0)  # 단기차입금 200 + 유동성장기부채 80 + 사채 300 + 장기차입금 400 (이자·리스·할인차금·대여금 제외)
        self.assertEqual([n for n, _ in b["debt_items"]], ["단기차입금", "유동성장기부채", "사채", "장기차입금"])

    def test_balance_separate_uses_total_equity(self):
        b = VAL.balance(annual_cfs(), "frmtrm_amount", False)
        self.assertEqual((b["eq"], b["eq_k"]), (1400.0, "자본총계"))

    def test_debt_names_with_total_word_and_lumped_financial_liabilities(self):
        rows = [row("BS", "자산총계", 10, ord_=1), row("BS", "유동부채", 5, ord_=2),
                row("BS", "유동 차입금 및 비유동차입금(사채 포함)의 유동성 대체 부분 합계", 80, ord_=3), row("BS", "부채총계", 500, ord_=4),
                row("BS", "비유동차입금(사채 포함)의 비유동성 부분", 120, ord_=5), row("BS", "기타금융부채", 9, ord_=6)]
        self.assertEqual(VAL.balance(rows, "thstrm_amount", False)["debt"], 200.0)
        lumped = [row("BS", "자산총계", 10, ord_=1), row("BS", "유동부채", 5, ord_=2), row("BS", "단기금융부채", 70, ord_=3),
                  row("BS", "파생상품부채", 4, ord_=4), row("BS", "유동비금융부채", 40, ord_=5), row("BS", "부채총계", 500, ord_=6),
                  row("BS", "장기금융부채", 130, ord_=7)]
        b = VAL.balance(lumped, "thstrm_amount", False)
        self.assertIsNone(b["debt"])  # 차입금을 따로 알 수 없음
        self.assertEqual(b["debt_fl"], 200.0)

    def test_contract_liability_word_is_not_bond(self):
        rows = [row("BS", "자산총계", 10, ord_=0), row("BS", "유동부채", 100, ord_=1), row("BS", "초과청구공사채무", 70, ord_=2),
                row("BS", "단기차입금", 30, ord_=3), row("BS", "부채총계", 500, ord_=4)]
        self.assertEqual(VAL.balance(rows, "thstrm_amount", False)["debt"], 30.0)

    def test_parent_ni_named_before_profit_row_and_no_nci(self):
        rows = [row("BS", "지배기업의 소유지분", 500, ord_=1), row("BS", "비지배지분", 20, ord_=2),
                row("CIS", "비지배지분순이익(손실)", 3, ord_=3), row("CIS", "지배기업소유주지분순익", 57, ord_=4),
                row("CIS", "지배기업의 소유주에게 귀속될 계속영업손익", 50, ord_=5), row("CIS", "당기순이익(손실)", 60, aid="ifrs-full_ProfitLoss", ord_=6)]
        self.assertEqual(VAL.net_income(rows, "thstrm_amount", True), (57.0, "지배주주순이익"))
        no_nci = [row("BS", "지배주주지분", 500, ord_=1), row("CIS", "당기순이익", 40, aid="ifrs-full_ProfitLoss", ord_=2)]
        self.assertEqual(VAL.net_income(no_nci, "thstrm_amount", True), (40.0, "지배주주순이익"))  # 비지배지분 없음 → 같음
        with_nci = no_nci + [row("BS", "비지배지분", 30, ord_=3)]
        self.assertEqual(VAL.net_income(with_nci, "thstrm_amount", True), (40.0, "당기순이익"))  # 귀속 구분 없음

    def test_subtotal_row_not_double_counted(self):
        rows = [row("BS", "자산총계", 10, ord_=0), row("BS", "유동부채", 100, ord_=1), row("BS", "차입금", 300, ord_=2), row("BS", "단기차입금", 100, ord_=3),
                row("BS", "장기차입금", 200, ord_=4), row("BS", "부채총계", 500, ord_=5)]
        self.assertEqual(VAL.balance(rows, "thstrm_amount", False)["debt"], 300.0)

    def test_net_income_parent_by_name_not_comprehensive(self):
        self.assertEqual(VAL.net_income(annual_cfs(), "thstrm_amount", True), (200.0, "지배주주순이익"))
        self.assertEqual(VAL.net_income(annual_cfs(), "bfefrmtrm_amount", False), (150.0, "당기순이익"))

    def test_single_statement_cis(self):
        rows = [row("CIS", "당기순이익", 50, ord_=1), row("CIS", "기타포괄손익", 5, ord_=2), row("CIS", "총포괄손익", 55, ord_=3),
                row("CIS", "지배기업 소유주지분", 48, ord_=4), row("CIS", "비지배지분", 2, ord_=5), row("CIS", "지배기업 소유주지분", 53, ord_=6)]
        self.assertEqual(VAL.net_income(rows, "thstrm_amount", True), (48.0, "지배주주순이익"))

    def test_depreciation(self):
        d = VAL.depreciation(annual_cfs(), "thstrm_amount")
        self.assertEqual((d["da"], d["da_amort"]), (100.0, True))
        d = VAL.depreciation([row("CF", "감가상각비", 30), row("CF", "사용권자산상각비", 5)], "thstrm_amount")
        self.assertEqual((d["da"], d["da_amort"]), (35.0, False))
        self.assertEqual(VAL.depreciation([row("CF", "조정", 40)], "thstrm_amount"), {"da": None, "da_amort": None})

    def test_quarter_cumulative(self):
        rows = [row("IS", "당기순이익", 30, ord_=1, thstrm_add_amount=f"{90 * B:,}", frmtrm_add_amount=f"{70 * B:,}"),
                row("IS", "지배기업소유주지분", 28, ord_=2, thstrm_add_amount=f"{85 * B:,}", frmtrm_add_amount=f"{66 * B:,}")]
        self.assertEqual(VAL.net_income_cum(rows, True), (85.0, 66.0, "지배주주순이익"))

    def test_shares_and_dividends(self):
        sh = VAL.share_counts([{"se": "보통주", "istc_totqy": "10,000,000", "tesstk_co": "500,000", "distb_stock_co": "9,500,000", "stlm_dt": "2026-09-30"},
                               {"se": "우선주", "istc_totqy": "1,000,000", "tesstk_co": "-", "distb_stock_co": "1,000,000"},
                               {"se": "합계", "istc_totqy": "11,000,000"}])
        self.assertEqual(sh, {"common": 10_000_000, "treasury": 500_000, "float": 9_500_000, "base": "2026-09-30", "pref": 1_000_000})
        kinds = VAL.share_counts([{"se": "보통주식", "istc_totqy": "16,000"}, {"se": "종류주식", "istc_totqy": "4,000"}, {"se": "합계", "istc_totqy": "20,000"}, {"se": "비고", "istc_totqy": "-"}])
        self.assertEqual((kinds["common"], kinds["pref"]), (16000, 4000))
        only_total = VAL.share_counts([{"se": "합계", "istc_totqy": "5,000", "tesstk_co": "0", "distb_stock_co": "5,000"}])
        self.assertEqual(only_total["common"], 5000)
        dv = VAL.dividends([{"se": "주당 현금배당금(원)", "stock_knd": "우선주", "thstrm": "510"},
                            {"se": "주당 현금배당금(원)", "stock_knd": "보통주", "thstrm": "500", "frmtrm": "-", "lwfr": "1,200"}], 2025)
        self.assertEqual(dv, {2025: 500, 2024: 0, 2023: 1200})
        dash = [{"se": "주당 현금배당금(원)", "stock_knd": "-", "thstrm": "750", "frmtrm": "700", "lwfr": "-"}, {"se": "주당 현금배당금(원)", "stock_knd": "-", "thstrm": "-"}]
        self.assertEqual(VAL.dividends(dash, 2025), {2025: 750, 2024: 700, 2023: 0})  # 보통주만 있는 회사: 종류 칸이 '-'
        vote = [{"se": "주당 현금배당금(원)", "stock_knd": "의결권 없는 주식", "thstrm": "15,050"}, {"se": "주당 현금배당금(원)", "stock_knd": "의결권 있는 주식", "thstrm": "15,000"}]
        self.assertEqual(VAL.dividends(vote, 2025)[2025], 15000)


class ValDart:
    """가상 DART: 회사 1곳 (연결), 3년 전 사업보고서, 3분기 보고서"""

    def __init__(self):
        self.calls = 0
        self.budget = 10**6
        self.log = []

    def document_text(self, rc, main_only=False):
        from test_biz import BIZ_DOC
        self.calls += 1
        self.log.append(("document.xml", rc))
        return BIZ_DOC

    def rows(self, path, **p):
        self.calls += 1
        self.log.append((path, p.get("bsns_year"), p.get("reprt_code"), p.get("fs_div")))
        if path == "fnlttSinglAcntAll.json":
            if p["bsns_year"] == 2025 and p["reprt_code"] == "11011":
                return annual_cfs() if p["fs_div"] == "CFS" else []
            if p["bsns_year"] == 2022 and p["fs_div"] == "CFS":
                return [dict(r, rcept_no="20230310000001") for r in annual_cfs()]
            if p["bsns_year"] == 2026 and p["reprt_code"] == "11014":
                return [row("BS", "자산총계", 3100, ord_=1), row("BS", "단기차입금", 250, ord_=2), row("BS", "부채총계", 1600, ord_=3),
                        row("BS", "지배기업소유주지분", 1450, ord_=4),
                        row("IS", "분기순이익", 60, ord_=5, thstrm_add_amount=f"{160 * B:,}", frmtrm_add_amount=f"{150 * B:,}"),
                        row("IS", "지배기업소유주지분", 55, ord_=6, thstrm_add_amount=f"{150 * B:,}", frmtrm_add_amount=f"{140 * B:,}")]
            return []
        if path == "alotMatter.json":
            return [{"se": "주당 현금배당금(원)", "stock_knd": "보통주", "thstrm": "1,000", "frmtrm": "900", "lwfr": "-"}]
        if path == "stockTotqySttus.json":
            if p["reprt_code"] != "11011":  # 분기보고서엔 표가 비어 있음 (실제로 흔함)
                return [{"se": "합계", "istc_totqy": "-", "tesstk_co": "-"}, {"se": "비고", "istc_totqy": "-"}]
            return [{"se": "보통주", "istc_totqy": "20,000,000", "tesstk_co": "1,000,000", "distb_stock_co": "19,000,000", "stlm_dt": "2025-12-31"}]
        return []


class ValBuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        build.DATA = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def builder(self):
        b = build.Builder(ValDart(), None, dt.date(2026, 12, 17))
        b.cos = {"90000001": {"n": "가상전자", "s": "900001", "acc": "12", "cap": 5000,
                              "_ar": ["20260310", "사업보고서 (2025.12)", "20260310000001"],
                              "lr": ["20261114", "분기보고서 (2026.09)", "20261114000001"], "_lrp": [2026, "11014"]},
                 "90000002": {"n": "가상스팩1호", "s": "900002"}}
        return b

    def test_scan_and_output(self):
        b = self.builder()
        b.scan_val()
        v = b.val["90000001"]
        self.assertEqual(sorted(v["years"]), ["2021", "2022", "2023", "2024", "2025"])
        self.assertEqual(v["years"]["2025"]["rc"], "20260310000001")
        self.assertEqual(v["years"]["2022"]["rc"], "20230310000001")  # 3년 전 사업보고서에서
        self.assertEqual(v["years"]["2025"]["base"], "2025-12-31")
        self.assertEqual(v["years"]["2023"]["base"], "2023-12-31")
        self.assertEqual((v["years"]["2025"]["dps"], v["years"]["2023"]["dps"]), (1000, 0))
        self.assertEqual(v["ttm"]["ni"], 210.0)  # 200 + 150 − 140
        self.assertEqual(v["q"]["eq"], 1450.0)
        self.assertEqual((v["sh"]["common"], v["sh"]["base"], v["sh"]["rc"]), (20_000_000, "2025-12-31", "20260310000001"))  # 사업보고서로 대신
        self.assertNotIn("90000002", b.val)  # 스팩 제외
        n = b.d.calls
        b.scan_val()
        self.assertEqual(b.d.calls, n)  # 새 보고서가 없으면 다시 부르지 않음
        out = b.val_output()
        self.assertEqual([y["y"] for y in out["90000001"]["years"]], [2025, 2024, 2023, 2022, 2021])
        self.assertIn("debt_items", out["90000001"]["years"][0])
        self.assertNotIn("debt_items", out["90000001"]["years"][1])
        self.assertIn("_meta", out)
        self.assertEqual(b.val["90000001"]["biz"]["p"][0], ["가상 식각장비", 62.5])  # 하는 일
        self.assertEqual(b.val["90000001"]["biz_rc"], "20260310000001")
        b.outputs = None
        import json
        build.save("biz.json", {"x": 1})
        self.assertTrue((build.DATA / "biz.json").exists())

    def test_new_quarter_only_refetches_quarter(self):
        b = self.builder()
        b.scan_val()
        b.d.log.clear()
        b.cos["90000001"]["lr"] = ["20261114", "[기재정정]분기보고서 (2026.09)", "20261120000009"]
        b.scan_val()
        self.assertEqual([x[0] for x in b.d.log], ["fnlttSinglAcntAll.json", "stockTotqySttus.json", "stockTotqySttus.json"])

    def test_minor_rule_change_refetches_but_keeps_old_until_done(self):
        b = self.builder()
        b.scan_val()
        before = b.val["90000001"]["years"]["2025"]["eq"]
        build.VAL.VAL_MINOR, old_minor = build.VAL.VAL_MINOR + 1, build.VAL.VAL_MINOR
        try:
            self.assertTrue(b.val_due("90000001"))

            class Boom(Exception):
                pass

            def fail(*a, **k):
                raise build.DartError("시험 실패")
            real = b.d.rows
            b.d.rows = fail
            b.val_one("90000001")
            self.assertEqual(b.val["90000001"]["years"]["2025"]["eq"], before)  # 실패해도 예전 값 유지
            b.d.rows = real
            b.state["val_day"] = "x"
            b.today = dt.date(2026, 12, 18)
            b.scan_val()
            self.assertEqual(b.val["90000001"]["m"], build.VAL.VAL_MINOR)
            self.assertFalse(b.val_due("90000001"))
        finally:
            build.VAL.VAL_MINOR = old_minor

    def test_daily_cap(self):
        b = self.builder()
        build.VAL_DAILY, old = 2, build.VAL_DAILY
        try:
            b.scan_val()
        finally:
            build.VAL_DAILY = old
        self.assertLessEqual(b.d.calls, 8)  # 한 회사 도중에는 멈추지 않지만, 다음 회사로 넘어가지 않음
        self.assertEqual(b.state["val_used"], b.d.calls)


if __name__ == "__main__":
    unittest.main()


T = lambda t: f'<TITLE ATOC="Y">{t}</TITLE>'
NOTES_DOC = (
    T("III. 재무에 관한 사항") + T("3. 연결재무제표 주석") + T("15. 판매비와관리비")
    + "<P>판매비와관리비의 내역은 다음과 같습니다. (단위: 백만원)</P><TABLE><TR><TH>구분</TH><TH>당기</TH><TH>전기</TH></TR>"
    + "<TR><TD>감가상각비</TD><TE>1,000</TE><TE>900</TE></TR></TABLE>"  # 판관비 일부 — 쓰면 안 됨
    + T("25. 법인세비용") + "<P>일시적차이 (단위: 백만원)</P><TABLE><TR><TH>구분</TH><TH>당기</TH></TR><TR><TD>감가상각비</TD><TE>77</TE></TR></TABLE>"
    + T("33. 현금흐름표")
    + "<P>(1) 영업활동에서 창출된 현금의 조정 내역은 다음과 같습니다.</P><TABLE><TR><TD COLSPAN=\"3\">(단위: 백만원)</TD></TR>"
    + "<TR><TH>구 분</TH><TH>당 기</TH><TH>전 기</TH></TR>"
    + "<TR><TD>감가상각비</TD><TE>12,000</TE><TE>11,000</TE></TR>"
    + "<TR><TD>무형자산상각비</TD><TE>3,000</TE><TE>2,500</TE></TR>"
    + "<TR><TD>사용권자산상각비</TD><TE>500</TE><TE>400</TE></TR>"
    + "<TR><TD>대손상각비</TD><TE>70</TE><TE>60</TE></TR>"
    + "<TR><TD>유형자산처분손실</TD><TE>9</TE><TE>8</TE></TR></TABLE>"
    + T("4. 재무제표") + T("5. 재무제표 주석")
    + "<P>영업활동에서 창출된 현금 (단위: 백만원)</P><TABLE><TR><TH>구분</TH><TH>당기</TH><TH>전기</TH></TR><TR><TD>감가상각비</TD><TE>5,000</TE><TE>4,000</TE></TR></TABLE>"
)
NATURE_DOC = (T("5. 재무제표 주석") + T("20. 비용의 성격별 분류")
              + "<P>비용의 성격별 분류는 다음과 같습니다. (단위: 천원)</P><TABLE><TR><TH>구분</TH><TH>제10(당)기</TH><TH>제9(전)기</TH></TR>"
              + "<TR><TD>원재료사용</TD><TE>900,000</TE><TE>800,000</TE></TR><TR><TD>감가상각비 및 무형자산상각비</TD><TE>250,000</TE><TE>(200,000)</TE></TR></TABLE>")


class NotesDaTest(unittest.TestCase):
    def test_cash_flow_note_in_consolidated_section(self):
        d = VAL.da_from_notes(NOTES_DOC, True)
        self.assertEqual((d["cur"], d["prior"], d["amort"]), (155.0, 139.0, True))  # 12,000+3,000+500 백만원 (대손상각비 제외)
        self.assertIn("영업활동에서 창출된 현금", d["src"])

    def test_separate_notes_for_separate_statements(self):
        self.assertEqual(VAL.da_from_notes(NOTES_DOC, False)["cur"], 50.0)

    def test_nature_of_expense_table_and_units(self):
        d = VAL.da_from_notes(NATURE_DOC, False)
        self.assertEqual((d["cur"], d["prior"], d["amort"]), (2.5, 2.0, True))  # 250,000천원 = 2.5억

    def test_split_prior_table_and_wrong_column_are_skipped(self):
        split = (T("3. 연결재무제표 주석") + T("33. 현금흐름")
                 + "<P>영업활동현금흐름 당기 (단위: 백만원)</P><TABLE><TR><TH>구분</TH><TH>금액</TH></TR><TR><TD>감가상각비</TD><TE>800</TE></TR></TABLE>"
                 + "<P>영업활동현금흐름 전기 (단위: 백만원)</P><TABLE><TR><TH>구분</TH><TH>금액</TH></TR><TR><TD>감가상각비</TD><TE>700</TE></TR></TABLE>")
        self.assertEqual(VAL.da_from_notes(split, True)["cur"], 8.0)
        only_prior = (T("3. 연결재무제표 주석") + T("33. 현금흐름")
                      + "<P>영업활동현금흐름 전기 (단위: 백만원)</P><TABLE><TR><TH>구분</TH><TH>금액</TH></TR><TR><TD>감가상각비</TD><TE>700</TE></TR></TABLE>")
        self.assertIsNone(VAL.da_from_notes(only_prior, True))
        odd = (T("3. 연결재무제표 주석") + T("39. 비용의 성격별 분류")
               + "<P>비용의 성격별 분류 (단위: 백만원)</P><TABLE><TR><TH>구분</TH><TH>당기</TH><TH>전기</TH></TR><TR><TD>감가상각비</TD><TE>300</TE><TE>13,000</TE></TR></TABLE>")
        self.assertIsNone(VAL.da_from_notes(odd, True))  # 당기·전기가 너무 다르면 버림

    def test_no_table(self):
        self.assertIsNone(VAL.da_from_notes(T("5. 재무제표 주석") + "<P>내용 없음</P>", False))


class StfaTest(unittest.TestCase):
    def test_short_term_financial_assets(self):
        rows = [row("BS", "자산총계", 1000, ord_=1), row("BS", "유동자산", 500, aid="ifrs-full_CurrentAssets", ord_=2),
                row("BS", "현금및현금성자산", 100, ord_=3), row("BS", "단기금융상품", 40, ord_=4),
                row("BS", "단기상각후원가금융자산", 30, ord_=5), row("BS", "단기당기손익-공정가치금융자산", 20, ord_=6),
                row("BS", "기타유동금융자산", 15, ord_=7), row("BS", "유동비금융자산", 12, ord_=7), row("BS", "단기대여금", 5, ord_=8), row("BS", "매출채권", 90, ord_=9),
                row("BS", "비유동자산", 500, aid="ifrs-full_NoncurrentAssets", ord_=10), row("BS", "장기금융상품", 70, ord_=11),
                row("BS", "자본총계", 600, aid="ifrs-full_Equity", ord_=12)]
        b = VAL.balance(rows, "thstrm_amount", False)
        self.assertEqual(b["stfa"], 90.0)  # 40 + 30 + 20 (기타·대여금·매출채권·장기 제외)
        self.assertEqual(len(b["stfa_items"]), 3)
        flat = [row("BS", "자산총계", 1000, ord_=1), row("BS", "현금및현금성자산", 100, ord_=2), row("BS", "자본총계", 600, ord_=3)]
        self.assertIsNone(VAL.balance(flat, "thstrm_amount", False)["stfa"])  # 유동·비유동 구분 없음


class NotesDaBuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        build.DATA = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_annual_without_cash_flow_depreciation_reads_notes(self):
        class NoCfDart(ValDart):
            def rows(self, path, **p):
                out = super().rows(path, **p)
                return [r for r in out if r.get("sj_div") != "CF"] if path == "fnlttSinglAcntAll.json" else out

            def document_text(self, rc, main_only=False):
                self.calls += 1
                self.log.append(("document.xml", rc))
                return NOTES_DOC

        b = build.Builder(NoCfDart(), None, dt.date(2026, 12, 17))
        b.cos = {"90000001": {"n": "가상전자", "s": "900001", "acc": "12", "cap": 5000,
                              "_ar": ["20260310", "사업보고서 (2025.12)", "20260310000001"],
                              "lr": ["20261114", "분기보고서 (2026.09)", "20261114000001"], "_lrp": [2026, "11014"]}}
        b.scan_val()
        ys = b.val["90000001"]["years"]
        self.assertEqual((ys["2025"]["da"], ys["2024"]["da"], ys["2023"].get("da")), (155.0, 139.0, None))
        self.assertIn("주석", ys["2025"]["da_src"])
        self.assertEqual(ys["2025"]["da_rc"], "20260310000001")
        self.assertIsNone(ys["2025"]["stfa"])  # 이 가상 표엔 '유동자산' 행이 없음 → 단기 금융자산 null
