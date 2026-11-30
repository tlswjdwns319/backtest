# backtest

미국 개별주 내재가치(적정가)와 안전마진 구간 매수의 과거 성과를 검증하는 정량 백테스트.
계산은 전부 Python(GitHub Actions)에서 수행하며 AI API는 호출하지 않는다.

## 결과 보는 곳
- `results/REPORT.md` 최종 보고서(현재 결과표, 순위, 권장 매수가, 백테스트, 적립식 비교, 한계)
- `results/*.csv|json` 원자료: `ranking`, `current_valuation`, `current_metrics`, `valuation_bands`,
  `backtest_summary`, `backtest_signals_forward`, `monthly_fair_value`, `strategy_compare(_pooled)`, `etf_compare`, `run_meta.json`

## 구조
- `src/sec.py` SEC EDGAR companyfacts 수집(10-K, 기간별 최초 공시값과 공시일 보존)
- `src/prices.py` Yahoo(yfinance) 가격, 수정주가(배당 재투자, 분할 반영)
- `src/valuation.py` 적정가: 5y/10y 밴드(분위수 25/50/75), DCF(10년 페이드), 성장 상대가치(비금융: 그레이엄식, 금융: ROE 정당 PBR)
- `src/backtest.py` 선행수익/초과수익/MDD/회복기간, 적립식 시뮬레이션(XIRR)
- `src/report.py`, `src/run_all.py` 지표 표, 순위, 리포트, 파이프라인
- `tests/` 합성 데이터 단위 테스트(미래정보 차단, 공식, 분할 환산 등). 결과와 무관

## 실행
Actions 탭에서 `backtest` 워크플로를 Run workflow. 로컬: `pip install -r requirements.txt && pytest && python -m src.run_all`.

## 방법론 핵심
- 점시점(point-in-time): 시점 d의 적정가는 공시일 <= d 인 10-K만 사용.
- 가정(할인율 10/9/8%, 영구성장 2.5%, 성장 클립 0~10%)은 사전 고정이며 백테스트 결과로 조정하지 않는다.
- 매수 추천 게이트: 풀링 백테스트가 지지하는 안전마진 구간에서만 "매수 후보". 아니면 추천 보류.

## 한계
생존편향(현재 보유 종목만), 종목선택 편향, SEC XBRL 2009 이후만 가능(20/30년 불가), 연간 값 기준 지연,
금융/보험/버크셔 근사. 자세한 내용은 `results/REPORT.md` 7장.

## 분리 원칙
다른 운영 저장소, 시크릿, 장부, 배포와 무관한 독립 저장소. 기본 `GITHUB_TOKEN` 외 시크릿을 쓰지 않는다. 개인 금액/계좌 정보 금지.
