"""금융상품 주석 시험용 가상 원문 (실제 공시 형식을 본떠 만든 가상 회사·가상 숫자)."""

# 당기손익-공정가치 측정 금융자산: 머리 3줄(기간 / 취득원가·장부금액 / 유동), 단위 천원
FVPL = """
<P>7. 금융자산</P><P>(1) 당기말과 전기말 현재 당기손익-공정가치 측정 금융자산의 내역은 다음과 같습니다.</P>
<TABLE BORDER="1"><THEAD>
<TR><TH ROWSPAN="3">구분</TH><TH COLSPAN="2">당기말</TH><TH COLSPAN="2">전기말</TH></TR>
<TR><TH>취득원가</TH><TH>장부금액</TH><TH>취득원가</TH><TH>장부금액</TH></TR>
<TR><TH>유동</TH><TH>유동</TH><TH>유동</TH><TH>유동</TH></TR>
</THEAD><TBODY>
<TR><TD>가상투자증권 ELB</TD><TE>3,000,000</TE><TE>3,050,000</TE><TE>-</TE><TE>-</TE></TR>
<TR><TD>파생결합증권(DLS)</TD><TE>1,000,000</TE><TE>990,000</TE><TE>2,000,000</TE><TE>2,100,000</TE></TR>
<TR><TD>수익증권</TD><TE>500,000</TE><TE>510,000</TE><TE>-</TE><TE>-</TE></TR>
<TR><TD>합계</TD><TE>4,500,000</TE><TE>4,550,000</TE><TE>2,000,000</TE><TE>2,100,000</TE></TR>
</TBODY></TABLE><P>(단위: 천원)</P>
"""
# 위 표의 단위가 표 뒤에 있으면 못 읽으므로, 실제처럼 표 앞에 단위를 둔 판
FVPL = FVPL.replace("내역은 다음과 같습니다.</P>", "내역은 다음과 같습니다. (단위: 천원)</P>").replace("<P>(단위: 천원)</P>", "")

# 현금및현금성자산: 머리 글자 사이 띄어쓰기 ('당 분 기'), 표 첫 줄에 단위
CASH = """
<P>5. 현금및현금성자산과 금융상품</P><P>보고기간종료일 현재 현금및현금성자산의 내역은 다음과 같습니다.</P>
<TABLE><TR><TD COLSPAN="4">(단위: 천원)</TD></TR>
<TR><TH>구 분</TH><TH>내 역</TH><TH>당 분 기</TH><TH>전 기</TH></TR>
<TR><TD ROWSPAN="3">현금및현금성자산</TD><TD>보통예금</TD><TE>1,000,000</TE><TE>900,000</TE></TR>
<TR><TD>환매조건부채권(RP)</TD><TE>2,500,000</TE><TE>4,000,000</TE></TR>
<TR><TD>MMT(정기예금신탁)</TD><TE>700,000</TE><TE>-</TE></TR>
</TABLE>
"""

# 미사용자금 운용내역: 운용금액(원금·평가금액) 두 칸, 단위 백만원
UNUSED = """
<P>다. 미사용자금의 운용내역</P><P>(기준일 : 2026년 09월 30일 ) (단위 : 백만원)</P>
<TABLE><THEAD>
<TR><TH ROWSPAN="2">종류</TH><TH ROWSPAN="2">운용상품명</TH><TH COLSPAN="2">운용금액</TH><TH ROWSPAN="2">계약기간</TH><TH ROWSPAN="2">실투자기간</TH></TR>
<TR><TH>원금</TH><TH>평가금액</TH></TR>
</THEAD><TBODY>
<TR><TD ROWSPAN="2">단기금융상품</TD><TD>발행어음</TD><TE>5,000</TE><TE>5,020</TE><TD>2026년 06월 ~ 2027년 06월</TD><TD>3개월</TD></TR>
<TR><TD>발행어음</TD><TE>3,000</TE><TE>3,010</TE><TD>2026년 07월 ~ 2027년 01월</TD><TD>2개월</TD></TR>
<TR><TD>기타금융상품</TD><TD>종합투자계좌(IMA)</TD><TE>2,000</TE><TE>2,000</TE><TD>-</TD><TD>1개월</TD></TR>
<TR><TD>계</TD><TD>계</TD><TE>10,000</TE><TE>10,030</TE><TD>-</TD><TD>-</TD></TR>
</TBODY></TABLE>
"""

# 금융상품이 아닌 표들: 자기주식 신탁, 연구개발(AWS ELB), 차입 약정
NOT_PRODUCTS = """
<P>나. 자기주식 취득 및 처분 현황 (기준일 : 2026년 09월 30일 ) (단위 : 주)</P>
<TABLE><TR><TH>취득방법</TH><TH>기초수량</TH><TH>기말수량</TH></TR>
<TR><TD>신탁계약에 의한 취득</TD><TE>10,000</TE><TE>5,000</TE></TR></TABLE>
<P>4. 연구개발실적(상세)</P>
<TABLE><TR><TH>과제명</TH><TH>내용</TH><TH>금액</TH></TR>
<TR><TD>가상 클라우드 모니터링</TD><TD>ELB 부하 분산 기능 연구</TD><TE>1,000</TE></TR></TABLE>
<P>(3) 당기말 현재 금융기관과 체결한 주요 약정사항은 다음과 같습니다. (단위: 천원)</P>
<TABLE><TR><TH>금융기관</TH><TH>내역</TH><TH>당기말</TH></TR>
<TR><TD>가상은행</TD><TD>시설자금대출(신탁)</TD><TE>1,000,000</TE></TR></TABLE>
"""

# 공정가치 표: 머리에 기간이 없고 제목이 '② 제 24(전)기말', 금액 칸에 단위가 붙음
PRIOR_ONLY = """
<P>공정가치 서열체계 수준 2로 분류된 항목의 가치평가기법은 다음과 같습니다.</P><P>② 제 24(전)기말</P>
<TABLE><TR><TH>구분</TH><TH>공정가치</TH><TH>가치평가기법</TH></TR>
<TR><TD>MMF</TD><TD>1,500,000천원</TD><TD>순자산가치법</TD></TR></TABLE>
"""

MENTION = "<P>회사는 여유자금 일부를 발행어음에 투자하고 있습니다.</P>"

QUARTER_DOC = FVPL + CASH + UNUSED + NOT_PRODUCTS + PRIOR_ONLY + MENTION
ANNUAL_DOC = FVPL.replace("3,050,000", "2,050,000")
