"""금융상품 주석 읽기 (가상 원문만)."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fin as FN  # noqa: E402
from fixtures_fin import CASH, FVPL, MENTION, NOT_PRODUCTS, PRIOR_ONLY, QUARTER_DOC, UNUSED  # noqa: E402


def one(doc):
    return FN.compact(FN.scan(doc))


class FinTest(unittest.TestCase):
    def setUp(self):
        self._rx = FN._BROKER_RX
        FN._BROKER_RX = re.compile("가상투자증권")  # 시험에서는 가상 증권사 이름만

    def tearDown(self):
        FN._BROKER_RX = self._rx

    def test_kind(self):
        self.assertEqual(FN.kind("주가연계파생결합사채"), "ELB")
        self.assertEqual(FN.kind("파생결합증권(ELS)"), "ELS")
        self.assertEqual(FN.kind("파생결합사채"), "DLB")
        self.assertEqual(FN.kind("종합투자계좌"), "IMA")
        self.assertEqual(FN.kind("수시RP(환매조건부채권등)"), "RP")
        self.assertEqual(FN.kind("특정금전신탁"), "신탁")
        self.assertIsNone(FN.kind("신탁계약에 의한 취득"))
        self.assertIsNone(FN.kind("RP2D 결정"))
        self.assertIsNone(FN.kind("CORPORATION"))
        self.assertIsNone(FN.kind("장기금융상품 가상물류㈜ 정기예금 지급보증 예금담보(DLS)"))  # 회사 이름 약자
        self.assertEqual(FN.kind("가상[Balance] ELB 128"), "ELB")

    def test_fvpl_book_value_current_and_prior(self):
        it = one(FVPL)["it"]
        self.assertEqual(it["ELB"]["cur"], 30.5)  # 장부금액 3,050,000천원 (취득원가 아님)
        self.assertIsNone(it["ELB"]["prior"])
        self.assertEqual(it["ELB"]["brokers"], ["가상투자증권"])
        self.assertEqual(it["DLS"]["cur"], 9.9)
        self.assertEqual(it["DLS"]["prior"], 21.0)
        self.assertIn("공정가치 측정 금융자산", it["ELB"]["title"])
        self.assertNotIn("수익증권", str(it))

    def test_spaced_header_and_unit_in_first_row(self):
        it = one(CASH)["it"]
        self.assertEqual(it["RP"]["cur"], 25.0)
        self.assertEqual(it["RP"]["prior"], 40.0)
        self.assertEqual(it["신탁"]["cur"], 7.0)  # MMT

    def test_unused_funds_valuation_amount(self):
        it = one(UNUSED)["it"]
        self.assertEqual(it["발행어음"]["cur"], 80.3)  # 평가금액 5,020 + 3,010 백만원 (원금과 겹쳐 더하지 않음)
        self.assertEqual(len(it["발행어음"]["rows"]), 2)
        self.assertEqual(it["IMA"]["cur"], 20.0)

    def test_not_products(self):
        self.assertEqual(one(NOT_PRODUCTS), {"it": {}, "mn": {}})

    def test_prior_only_table_and_inline_unit(self):
        it = one(PRIOR_ONLY)["it"]
        self.assertIsNone(it["MMF"]["cur"])
        self.assertEqual(it["MMF"]["prior"], 15.0)

    def test_mention_without_table(self):
        res = one(MENTION)
        self.assertEqual(res["it"], {})
        self.assertIn("발행어음", res["mn"]["발행어음"])

    def test_whole_document_keeps_largest_table(self):
        res = one(QUARTER_DOC)
        self.assertEqual(set(res["it"]), {"ELB", "DLS", "RP", "신탁", "발행어음", "IMA", "MMF"})
        self.assertNotIn("발행어음", res["mn"])  # 표에서 금액을 찾았으면 언급 목록에는 넣지 않음

    def test_financial_group_reads_only_separate_notes_and_unused_funds(self):
        from fixtures_fin import STRUCTURED_DOC, T
        doc = T("II. 사업의 내용") + T("1. (금융업)사업의 개요") + STRUCTURED_DOC  # 증권·보험 자회사가 있는 그룹
        res = one(doc)
        self.assertEqual(res["it"]["ELB"]["cur"], 30.5)  # 별도 주석 값 (연결 주석의 9,990억 아님)
        self.assertEqual(res["it"]["ELB"]["basis"], "별도 주석")
        self.assertEqual(res["it"]["발행어음"]["cur"], 80.3)  # 미사용자금 운용내역
        self.assertEqual(res["it"]["발행어음"]["basis"], "미사용자금 운용내역")
        self.assertNotIn("RP", res["it"])  # 특수관계자 주석·대주주 거래 표는 안 읽음
        self.assertEqual(res["it"]["DLS"]["cur"], 9.9)  # 퇴직급여 사외적립자산(900억)이 아니라 별도 주석 값
        self.assertIn("검토", res["mn"]["ELS"])  # 본문 언급도 별도 주석에서만 ('연결회사는 ELS를 발행' 아님)

    def test_plain_group_also_reads_consolidated_notes(self):
        from fixtures_fin import STRUCTURED_DOC
        res = one(STRUCTURED_DOC)  # 금융업 절이 없는 회사
        self.assertEqual(res["it"]["ELB"]["cur"], 9990.0)
        self.assertEqual(res["it"]["ELB"]["basis"], "연결 주석")
        self.assertEqual(res["it"]["DLS"]["cur"], 9.9)  # 퇴직급여 표는 여전히 제외
        self.assertNotIn("RP", res["it"])

    def test_negative_is_not_holding(self):
        doc = FVPL.replace("3,050,000", "(3,050,000)")
        self.assertNotIn("ELB", one(doc)["it"])  # 금액이 없는 행은 빠짐

    def test_base_date_and_eok(self):
        self.assertEqual(FN.base_date("분기보고서 (2026.09)"), "2026-09-30")
        self.assertEqual(FN.base_date("[기재정정]사업보고서 (2025.12)"), "2025-12-31")
        self.assertEqual(FN.base_date("반기보고서 (2026.06)"), "2026-06-30")
        self.assertIsNone(FN.base_date("사업보고서"))
        self.assertEqual(FN.eok(15_000_000_000), 150.0)
        self.assertEqual(FN.eok(9_000_000), 0.09)


if __name__ == "__main__":
    unittest.main()
