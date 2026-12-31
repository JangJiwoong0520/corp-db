"""하는 일(사업의 개요·주요 제품) 발췌 — 가상 회사·가상 문장만."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))

import biz as BZ  # noqa: E402

T = lambda t: f'<TITLE ATOC="Y">{t}</TITLE>'
BIZ_DOC = (
    T("I. 회사의 개요") + "<P>당사는 1999년에 설립되었습니다.</P>"
    + T("II. 사업의 내용") + T("1. 사업의 개요")
    + "<P>※ 상세 내용은 '2. 주요 제품 및 서비스'를 참고하시기 바랍니다.</P>"
    + "<P>반도체 장비 산업은 경기 변동에 민감한 산업입니다.</P>"
    + "<P>가. 당사는 가상 식각장비와 세정장비를 제조하여 국내외 반도체 회사에 판매하는 사업을 영위하고 있습니다. 연결회사는 가상전자부품을 통해 부품 사업도 하고 있습니다.</P>"
    + "<TABLE><TR><TD>당사는 표 안 문장입니다</TD></TR></TABLE>"
    + "<P>당사의 본사는 가상시에 있으며 매출의 70%를 수출로 얻고 있습니다.</P>"
    + T("2. 주요 제품 및 서비스")
    + "<P>(단위: 백만원, %)</P><TABLE><THEAD><TR><TH>사업부문</TH><TH>매출유형</TH><TH>품 목</TH><TH>구체적용도</TH><TH>매출액</TH><TH>비율</TH></TR></THEAD><TBODY>"
    + "<TR><TD>장비부문</TD><TD>제품</TD><TD>가상 식각장비</TD><TD>반도체 제조</TD><TE>6,250</TE><TE>62.5%</TE></TR>"
    + "<TR><TD>장비부문</TD><TD>제품</TD><TD>가상 세정장비</TD><TD>반도체 제조</TD><TE>2,500</TE><TE>25.0</TE></TR>"
    + "<TR><TD>부품부문</TD><TD>상품</TD><TD>가상 부품</TD><TD>유지보수</TD><TE>1,250</TE><TE>12.5</TE></TR>"
    + "<TR><TD>합계</TD><TD>-</TD><TD>-</TD><TD>-</TD><TE>10,000</TE><TE>100.0</TE></TR></TBODY></TABLE>"
    + T("3. 원재료 및 생산설비") + "<P>원재료는 가상 금속입니다.</P>"
)


class BizTest(unittest.TestCase):
    def test_overview_picks_company_sentences(self):
        b = BZ.business(BIZ_DOC)
        self.assertTrue(b["t"].startswith("당사는 가상 식각장비와 세정장비를 제조하여"))
        self.assertIn("연결회사는 가상전자부품을 통해", b["t"])
        self.assertNotIn("참고하시기", b["t"])
        self.assertNotIn("표 안 문장", b["t"])
        self.assertNotIn("1999년", b["t"])  # 다른 장(회사의 개요) 문장은 안 씀
        self.assertLessEqual(len(b["t"]), BZ.MAX_TEXT)

    def test_products_by_share(self):
        self.assertEqual(BZ.business(BIZ_DOC)["p"], [["가상 식각장비", 62.5], ["가상 세정장비", 25.0], ["가상 부품", 12.5]])

    def test_group_with_prefixed_titles_and_no_share_column(self):
        doc = (T("II. 사업의 내용") + T("1. (제조서비스업)사업의 개요") + "<P>당사는 가상 지주회사로서 자회사 관리 사업을 영위합니다.</P>"
               + T("2. (제조서비스업)주요 제품 및 서비스") + "<TABLE><TR><TH>구분</TH><TH>내용</TH></TR><TR><TD>가상</TD><TD>설명</TD></TR></TABLE>")
        b = BZ.business(doc)
        self.assertEqual(b, {"t": "당사는 가상 지주회사로서 자회사 관리 사업을 영위합니다."})

    def test_cleanup_images_headings_long_names_and_small_totals(self):
        doc = (T("II. 사업의 내용") + T("1. 사업의 개요")
               + "<P>사업의 개요 (1) 기업 개요당사는 가상 의약품을 수입·유통하는 사업을 영위하여 왔습니다.</P>"
               + "<P>가상조직도_2025.12.31.jpg 가상조직도_2025.12.31 당사의 자회사들은 가상 소재 사업을 영위합니다.</P>"
               + T("2. 주요 제품 및 서비스")
               + "<TABLE><TR><TH>부문</TH><TH>주요 제품</TH><TH>비율</TH></TR>"
               + "<TR><TD>가전</TD><TD>가상TV, 가상모니터, 가상냉장고, 가상세탁기, 가상에어컨, 가상스마트폰, 가상PC 등</TD><TD>60.0</TD></TR>"
               + "<TR><TD>부품</TD><TD>가상칩</TD><TD>40.0</TD></TR></TABLE>")
        b = BZ.business(doc)
        self.assertTrue(b["t"].startswith("당사는 가상 의약품을"))
        self.assertNotIn(".jpg", b["t"])
        self.assertIn("당사의 자회사들은 가상 소재", b["t"])
        self.assertTrue(b["p"][0][0].endswith("…") and len(b["p"][0][0]) <= 40)
        small = (T("2. 주요 제품 및 서비스") + "<TABLE><TR><TH>구분</TH><TH>비율</TH></TR><TR><TD>지주회사</TD><TD>0.8</TD></TR></TABLE>")
        self.assertIsNone(BZ.business(small))  # 합 0.8% — 다른 표로 보고 버림

    def test_nothing_found(self):
        self.assertIsNone(BZ.business(T("I. 회사의 개요") + "<P>내용</P>"))


if __name__ == "__main__":
    unittest.main()
