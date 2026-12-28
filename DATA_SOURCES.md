# KOSPI·KODEX 리서치 데이터 소스

## 원칙

1. 공식 발표기관과 기업 IR을 1순위로 사용한다.
2. 거래소·지수·시세 원천 또는 이를 직접 재배포하는 페이지를 가격 확인에 사용한다.
3. Investing.com 경제 캘린더는 탐색용이며, 중요 일정은 공식 발표기관에서 재확인한다.
4. Reuters·AP 등 통신사는 사건의 맥락과 시장 반응을 교차 확인할 때 사용한다.
5. 검색 결과 요약만으로 핵심 수치를 확정하지 않고 가능한 한 원문을 연다.
6. 출처마다 갱신 시각과 시장 상태를 기록한다.
7. 고정 소스만 순회하지 말고 발행 전 최신 헤드라인과 가격 이상 움직임에서 새 사건을 역추적한다.

출처가 충돌하면 `정부·거래소·공시·기업 원문 > 직접 시세 원천 > Reuters·AP 등 통신사 > 경제 캘린더·검색 요약 > 소셜·커뮤니티` 순으로 판단한다. 확정 공시가 아닌 핵심 사건은 가능하면 서로 독립적인 신뢰 출처 두 곳으로 교차 확인한다.

## 개방형 이슈 발견 소스

| 발견 경로 | 우선 소스 | 사용 목적 | 확정 규칙 |
|---|---|---|---|
| 공시·규제 | DART·KIND·SEC EDGAR·거래소·정부기관 | 계약, 증자, 조사, 제재, 지분·포트폴리오 변화 | 원문 문구와 법적 형식을 그대로 구분 |
| 기업 원문 | IR, 실적콜, 뉴스룸, 프레젠테이션 | 공급계약, CAPEX, 고객 수요, 가이던스 | 고객명·금액·기간 비공개 여부까지 기록 |
| 주요 속보 | Reuters, AP, Axios, Bloomberg, FT, WSJ, CNBC | 강제청산, 블록딜, 정책·지정학, 시장 반응 | 가능하면 원문 1개와 독립 출처 1개 교차 확인 |
| 가격 이상 | KRX, Nasdaq·NYSE, CME, 공식 ETF·지수 시세 | 급등락, 거래량 급증, 장중 급반전의 원인 탐색 | 가격은 사건의 증거가 아니라 검증 신호로 사용 |
| 소셜·커뮤니티 | 공식 계정, 업계 게시물, 포럼 | 아직 색인되지 않은 사건의 탐색 단서 | 단독 근거로 공개하지 않고 원문을 찾지 못하면 제외 |

### 매일 확인할 비정형 검색군

- 강제청산·자금: `liquidation`, `forced selling`, `margin call`, `block trade`, `redemption`, `portfolio sale`
- 공급 부족: `long-term supply agreement`, `prepayment`, `capacity reservation`, `sold out`, `allocation`
- 정책·운영: `export control`, `sanction`, `investigation`, `outage`, `recall`, `strike`, `shipping disruption`
- 실적 변화: `guidance cut`, `capital raise`, `downgrade`, `order cancellation`, `customer concentration`

발견 후보는 `.agents/skills/kospi-daily-research/references/issue-radar.md`의 기준으로 순위를 매긴다. 검색량이나 소셜 반응만으로 중요도를 높이지 않는다.

## 소스 매트릭스

| 영역 | 1차·공식 소스 | 보조 소스 | 확인 항목 |
|---|---|---|---|
| KOSPI·KOSPI200·종목 | [KRX](https://data.krx.co.kr/), KRX 기반 국내 시세 | [네이버 금융](https://finance.naver.com/) | 현재가, OHLC, 시장 폭, 투자자·프로그램 수급 |
| 배당·결제 일정 | [거래소 시장안내](https://kind.krx.co.kr/), [DART](https://dart.fss.or.kr/), 기업 IR | 한국예탁결제원·증권사 일정 | 휴장·결제일, 배당부 최종일·배당락일·배당기준일, 주총 의결권과의 차이 |
| 세금 관련 매매 | [국세청](https://www.nts.go.kr/), [국가법령정보센터](https://www.law.go.kr/) | KRX 투자자별 거래실적·증권사 집계 | 해당 귀속연도, 고배당기업 분리과세 요건·신청, 대주주 보유액·지분율 판정, 매도·재매수 가능 시점 |
| KODEX 레버리지 | [삼성자산운용](https://www.samsungfund.com/), KRX | 네이버 금융 | 현재가, NAV, 거래량, 투자자 수급 |
| TQQQ | [ProShares](https://www.proshares.com/), Nasdaq | Yahoo Finance 차트 응답 | 미국 정규장 일봉, 거래량, 이동평균 계산 입력 |
| USD/KRW | [한국은행 ECOS](https://ecos.bok.or.kr/), 서울외환시장 | [Investing.com USD/KRW](https://www.investing.com/currencies/usd-krw) | 현재가·종가·범위·확인 시각 |
| 한국 경제 | [한국은행](https://www.bok.or.kr/), [산업통상자원부](https://www.motie.go.kr/), [통계청](https://kostat.go.kr/) | Investing.com | 금통위, 경상수지, 수출입, 물가 |
| 국내 뉴스심리 | [한국은행 금융·경제 스냅샷](https://snapshot.bok.or.kr/dashboard/C8), ECOS | [신지수 공표 안내](https://www.bok.or.kr/portal/bbs/B0000502/view.do?menuNo=201265&nttId=11064326) | 일별 신NSI `523U001/D/A001`, 주간 공표. 관측일, 7일 전 대비, 완결 3개월 평균 |
| 국내 경기선행 | [국가데이터처 KOSIS](https://kosis.kr/visual/economyBoard/economyJipyo.do?lang=ko&listId=130&unitySrvcId=641) | 산업활동동향 보도자료 | 월별 순환변동치 `DT_1C8015`, 관측월·전월 대비. 과거월 수정 가능 |
| 미국 통화정책 | [Federal Reserve](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) | Investing.com | 회의·성명·의사록·기자회견 |
| 미국 물가·고용 | [BLS](https://www.bls.gov/schedule/), [DOL](https://www.dol.gov/) | Investing.com | CPI, PPI, 고용, 실업수당 |
| 미국 GDP·PCE | [BEA](https://www.bea.gov/news/schedule) | Investing.com | GDP, 소득·소비, PCE |
| 미국 국채 | [U.S. Treasury](https://home.treasury.gov/resource-center/data-chart-center/interest-rates), [FRED](https://fred.stlouisfed.org/) | Investing.com | 3M·2Y·10Y 절대금리, 장단기 금리차 |
| 메모리 가격 | [TrendForce DRAMeXchange](https://www.trendforce.com/price/dram/dram_spot) | 기업 실적자료 | DRAM·NAND 현물, 계약가격 전망 |
| 삼성전자 | [Samsung Electronics IR](https://www.samsung.com/global/ir/) | Reuters | 실적, HBM, DRAM, NAND, CAPEX |
| SK하이닉스 | [SK hynix IR](https://www.skhynix.com/ir/UI-FR-IR01/) | 뉴스룸·Reuters | 실적, HBM, 수율, CAPEX, 고객 수요 |
| Micron | [Micron IR](https://investors.micron.com/) | Reuters | 실적, 가격, CAPEX, HBM |
| 미국 빅테크 | 각 기업 IR | Reuters·AP | 실적, Cloud, AI CAPEX, 수익화 |
| 경제 일정 탐색 | 각 공식 캘린더 | [Investing.com 경제 캘린더](https://www.investing.com/economic-calendar/) | 실제·예상·이전, 중요도 |

### 공개 대시보드의 최신 시세

- 브라우저는 Amplify의 동일 출처 읽기 전용 경로를 통해 Naver Finance가 제공하는 KRX 지수·수급·시장 폭·프로그램 및 국내 종목 시세 JSON을 조회한다.
- 허용 경로는 KOSPI·KOSDAQ, KODEX 레버리지(122630)·삼성전자(005930)·SK하이닉스(000660)의 `basic`·`integration` 응답과 USD/KRW 하나은행 고시환율 응답으로 제한한다. 기술적 분석의 KODEX 차트에는 종목코드와 조회 범위를 고정한 일봉 7개 페이지, TQQQ 비교 차트에는 기간과 간격을 고정한 Yahoo Finance 2년 일봉 응답만 추가로 허용한다. 독자에게 표시하는 최대 기간은 1년이며 그 앞의 원자료는 5·20·60 이동평균, 볼린저밴드와 스토캐스틱을 첫 표시 봉부터 계산하기 위한 숨은 선행 구간으로만 사용한다.
- 응답의 종목 코드, 거래 시각, 거래일, OHLC 범위와 숫자 형식을 검증한 뒤 화면에 반영한다. 하나라도 실패하면 발행 시 검증한 불변 스냅샷을 그대로 표시한다.
- 기술적 분석 화면은 같은 `basic`·`integration` 응답에서 KODEX 현재가·OHLC, 누적 거래량·거래대금, 기간 수익률과 최근 5거래일 투자자별 순매매 수량을 읽는다. KOSPI·KODEX·TQQQ의 최대 1년 일봉·거래량은 각각 캔들, 5·20·60일 이동평균과 거래량으로 표시한다. 투자자별 수급표는 가격·거래량 차트와 분리하고 체결 주도 매수·매도 비율로 해석하지 않는다.
- 3개월 일봉 이력은 브라우저 세션에서 15분간 재사용하고 저장소 스냅샷으로 복제하지 않는다. 같은 날짜의 일봉이 여러 건이면 거래량이 큰 유효 행을 사용하고, 거래량이 0인 개장 전 임시 행과 OHLC 범위를 벗어난 행은 제외한다.
- 장 종료 후 다음 거래일 전에 종목 OHLC·누적 필드가 비어 있더라도 `dealTrendInfos`의 확정 종가·거래량·최근 투자자 순매매는 독립적으로 사용한다. 응답에 없는 고가·저가·거래대금은 추정하지 않는다.
- 현재 공개 응답에는 체결별 Bid/Ask와 공격 주문 방향이 없다. 최근 1분봉 OHLCV의 가격 변화와 거래량을 표준정규 BVC로 배분해 추정 매수량·추정 매도량·순압력·누적 순압력(CVD)을 계산한다. 이 값은 실제 체결 방향이 아니라 `분봉 기반 추정 순압력`으로 표시한다.
- 일별 요약은 `assets/data/kodex-volume-pressure.json`, 날짜별 1분봉은 `assets/data/kodex-intraday/YYYY-MM-DD.json`, 거래일 색인은 `assets/data/kodex-intraday-index.json`에 보존한다. 첫 관측 봉과 15:20 이후 종가 단일가는 중립 처리하며, 일봉 대비 미포착 거래량도 일별 요약에서 50:50으로 반영한다.
- 분봉 포착률이 95% 미만이거나 100.5%를 초과하는 날, 15:30 종가 봉이 없는 날, 분봉 수가 300개 미만인 날은 저장하지 않는다. 첫 공개 봉이 09:00~09:05 사이라면 실제 응답만 보존하고 앞선 분봉을 임의 생성하지 않는다. 기존 날짜는 명시적인 교체 없이 덮어쓰지 않는다.
- 공개 차트는 일봉과 1·5·15·30·60분봉을 전환한다. 막대 전체 높이는 실제 거래량을 유지하고, 각 봉의 CVD 변화량(순압력)을 거래량 대비 상대 강도로 환산해 같은 막대 안에 빨강 매수 우위·파랑 매도 우위로 채운다. 노란선은 누적 순압력 CVD를 같은 거래량 영역에 겹쳐 표시한다. 추정값이 없는 이전 일봉은 기존 종가 방향별 거래량만 유지한다.
- 분봉 네비게이터는 선택 거래일을 포함해 최대 네 거래일을 표시하고 기본 손잡이는 최근 두 거래일을 가리킨다. 지표 계산에는 최대 14거래일의 선행 분봉을 별도로 사용한 뒤 화면에는 네 거래일만 남긴다. 보존 분봉보다 앞선 계산 구간은 Yahoo Finance의 KOSPI·KODEX 5분봉 한 달 응답으로 보완하되 화면·X-ray·상세값은 기존 Naver Finance와 자체 보존 분봉을 우선한다. 전체 1분봉을 펼쳐 예상 렌더 봉이 800개를 넘으면 5분 이상으로 자동 집계한다. KOSPI의 외국인 장중 수급은 요청량을 억제하기 위해 최근 두 거래일에만 결합하고 그보다 앞선 계산 구간은 가격·거래량 X-ray만 경량 조회한다.
- 매일 평일 16:20 KST의 예약 작업이 최근 공개 완료 세션을 다시 확인해 누락된 날짜의 요약·분봉·색인만 추가한다. 원천 장애나 휴장으로 새 값이 없으면 기존 누적 파일을 그대로 유지한다.
- 최신 시세·수급의 시각과 리서치의 분석 시각을 분리한다. 대응 점수·시나리오·기준선·해설은 새 가격만으로 자동 재작성하지 않는다.

## FRED 시리즈

| 시리즈 | 의미 | URL |
|---|---|---|
| `T10Y2Y` | 10년물 - 2년물 | https://fred.stlouisfed.org/series/T10Y2Y |
| `T10Y3M` | 10년물 - 3개월물 | https://fred.stlouisfed.org/series/T10Y3M |

차트 스크립트는 FRED CSV를 직접 내려받으며 결측치 `.`를 제외한다. 두 시리즈의 최신 관측일이 다르면 각 선의 최신 날짜를 따로 표기한다.

## 시각·단위 규칙

- 보고서 기준 시각: `YYYY-MM-DD HH:MM KST`
- 미국 일정: 원래 `ET` 또는 `PT`와 변환한 `KST`를 함께 기록
- 금리: `%`, 금리차: `%p`
- 국내 수급: `억원` 또는 `조원`, 단위를 표에 명시
- 가격: 통화 단위를 열 제목 또는 값에 포함
- 장중 데이터는 `실시간`이라고 단정하지 말고 출처의 표시 시각을 그대로 쓴다.

## 장 마감 확정값 보존

- KRX 거래일 캘린더 또는 거래소 일별 지수 원천에서 확인한 거래일 순서를 `research/evaluation/trading-sessions.json`에 오름차순으로 보존한다. 원천 기준 시각·출처·원문 해시를 함께 기록하며, 전망의 목표일과 `previousSessionDate`는 이 순서에서 서로 붙어 있어야 한다.
- KOSPI 최종 OHLC는 KRX 기반 일봉 또는 Naver Finance의 KOSPI 일봉 원천을 사용하고 `marketStatus=CLOSE`, 거래일과 15:30 KST 이후 기준 시각을 확인한다.
- KODEX 레버리지 최종 OHLC·거래량은 KRX 또는 Naver Finance의 일봉 원천을 우선한다. 저장된 1분봉은 장중 경로·최대 유리·불리 움직임 확인에만 사용하고 일봉 시가나 실제 Bid/Ask 체결 정답으로 대체하지 않는다.
- 외국인·기관·개인 현물, 프로그램 차익·비차익, 시장 폭은 장 종료 뒤 최종 `basic`·`integration` 응답의 거래일과 상태가 일치할 때 보존한다.
- 수급 지속성 가설의 `flow_trajectory_v1`은 09:30, 10:00, 14:00, 15:30의 외국인 현물·프로그램 비차익·전체 누적값을 각 시각의 출처·원문 해시와 함께 별도 보존한다. 값을 확보하지 못한 앵커도 예정 시각·확인 시각·원천 상태·누락 사유·해시를 남긴다. 전망에 봉인한 입력과 실제 앵커가 일치하고 필수 변화량·지속성 feature가 모두 있는 최근 적격 20거래일 커버리지가 100%일 때만 수급 가설의 승격 차단이 자동 해제된다.
- 확정값은 `research/evaluation/actuals/YYYY-MM-DD.json` 한 파일에 `source`, `asOf`, `fetchedAt`, `marketStatus`, `bizdate`와 원문 또는 정규화 결과의 SHA-256을 함께 저장한다. `closeSnapshot`의 KODEX·현물 수급·프로그램·시장 폭도 묶음별 원천 시각·출처·해시·단위를 가진다. 이 묶음 중 하나라도 가져오지 못하면 임의의 0이나 부분 스냅샷 대신 전체 누락 사유를 남긴다.
- `market-dashboard-YYYYMMDD-HHMM.json`의 고가·저가는 스냅샷 시점까지의 값이므로 장 마감 실제값으로 쓰지 않는다. 다음 보고서의 반올림 문장, 공개 글의 메타 시각, Git 커밋 시각도 실제값이나 배포 완료 시각을 대신하지 않는다.
- 최종값을 복구할 수 없는 과거 거래일은 추정하거나 다음 보고서에서 역산하지 않고 `미정산`으로 남긴다.

## 교차 검증 체크리스트

- 초기 수집의 `investor-flows.json`은 삼성전자·SK하이닉스의 네이버 `integration.dealTrendInfos`에서 가져온 최근 두 거래일 순매수 수량(주)이다. 거래시장 미지정 자료이므로 방향을 찾는 용도로만 쓴다. 공개 수치는 출처와 집계 시점이 명확한 자료로 교차 확인한다. 종가를 곱해 금액을 만들거나 장 직후 종목 순매매를 사후 지수 집계로 나눠 비중을 추정하지 않는다.

- 지수 등락률과 전일 종가가 산술적으로 일치하는가
- 종목 가격의 시가·고가·저가 범위 안에 현재가가 있는가
- 현물·선물 수급 단위가 계약수와 금액 중 무엇인지 구분했는가
- 미국 종가와 시간외 등락을 섞지 않았는가
- 경제 일정의 날짜가 KST 변환 후 하루 바뀌는지 확인했는가
- ADR·EWY가 한국장의 기존 움직임을 후행 반영했는지 확인했는가
- 기사 속 전망과 기업·기관의 확정 발표를 구분했는가
- 공개주식 매각을 펀드 폐쇄·파산으로 확대 해석하지 않았는가
- MOU·협상·장기공급계약·공시 매출액을 정확히 구분했는가
- 오늘의 제목과 첫 분석이 이슈 레이더 최상위 사건을 반영하는가

## 삼성전자·SK하이닉스 시장별 시세

- 전 거래일 KRX 종가와 등락률은 수집 결과의 `krxCloses`에서 확인한다. [삼성전자 KIND](https://kind.krx.co.kr/common/stockprices.do?isurCd=00593&method=searchStockPricesMain)와 [SK하이닉스 KIND](https://kind.krx.co.kr/common/stockprices.do?isurCd=00066&method=searchStockPricesMain)의 해당 거래일 마감값 또는 다음 거래일 전일가를 Yahoo Finance KSC 일봉(.KS)의 수정 전 종가와 대조한다. 등락률은 연속한 두 KRX 거래일의 종가로 계산한다.
- 거래시장 미지정 일별 가격은 KRX 종가로 인용하지 않는다. [NXT 거래시간](https://www.nextrade.co.kr/transactionSys/content.do)과 응답의 세션명·상태·가격 범위·원천 시각을 검사하고 프리마켓과 애프터마켓을 분리한다. 확인되지 않은 가격은 제외한다.
- 기사와 보고서에는 각각 `{{fastTable}}`을 한 번 넣는다. 두 종목의 가격·등락률과 NXT 가격은 직접 쓰지 않는다. 최종조회로 표와 대시보드에 검증값 및 링크가 추가된다. 검증 실패 시 해당 수치에 근거한 해석도 제외한다.
