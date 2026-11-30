"""고정 설정. 백테스트 결과를 본 뒤 수정 금지(사전 고정 가정)."""

TICKERS = ["AAPL", "BRK-B", "AMZN", "MSFT", "GOOG", "GOOGL", "WMT", "KO", "CB",
           "BAC", "CVX", "AXP", "PGR", "CI", "NVDA", "PEP", "T", "ABNB", "NKE"]
ETFS = ["VOO", "QQQM", "SCHD", "JEPQ"]
BENCH = "SPY"  # S&P500 총수익률 대용(배당 포함 수정주가)

DISPLAY = {"BRK-B": "BRK.B"}
NAMES = {"AAPL": "애플", "BRK-B": "버크셔 해서웨이 B", "AMZN": "아마존", "MSFT": "마이크로소프트",
         "GOOG": "알파벳 C", "GOOGL": "알파벳 A", "WMT": "월마트", "KO": "코카콜라", "CB": "처브",
         "BAC": "뱅크오브아메리카", "CVX": "셰브론", "AXP": "아메리칸 익스프레스", "PGR": "프로그레시브",
         "CI": "시그나", "NVDA": "엔비디아", "PEP": "펩시코", "T": "AT&T", "ABNB": "에어비앤비", "NKE": "나이키"}

# GOOG는 GOOGL과 같은 회사: SEC 재무와 분할 이력은 GOOGL 것을 공유
COMPANY_KEY = {"GOOG": "GOOGL"}
# 재무제표 기준 FCF가 의미 없는 업종: 이익/장부가치 기반 모델 사용
FINANCIALS = {"BRK-B", "CB", "BAC", "AXP", "PGR"}
# BRK.B는 SEC에 A주 환산 기준으로 보고됨 (A주 1주 = B주 1500주)
CLASS_RATIO = {"BRK-B": 1500.0}
# 풀링 통계에서 중복 제외(같은 회사)
POOL_EXCLUDE = {"GOOG"}

# 시나리오: 할인율, 성장률 배율, 밴드 분위수 (결과를 보기 전 사전 고정)
SCEN = {
    "cons": dict(r=0.10, gscale=0.5, q=0.25),
    "base": dict(r=0.09, gscale=1.0, q=0.50),
    "opt":  dict(r=0.08, gscale=1.25, q=0.75),
}
G_TERM = 0.025          # 영구성장률
G0_CLIP = (0.0, 0.10)   # 과거 CAGR 클립
G_CAP = 0.12            # 배율 적용 후 상한
FADE_YEARS = 10
FIN_G = 0.03            # 금융 정당 PBR 성장률
FIN_ROE_CAP = 0.25
BAND_WINDOWS = [60, 120]   # 개월(5년, 10년)
BAND_MIN = 36
MIN_MODELS = 2          # 모델 3개 중 최소 유효 개수

THRESHOLDS = [0, 5, 10, 15, 20, 25, 30, 40]
HORIZONS = [1, 3, 5, 10]
WINDOWS = {"10y": 10, "max": None}   # 20년/30년은 SEC XBRL(2009~) 한계로 max와 동일
DCA_AMOUNT = 100.0       # 가상 단위 금액(개인 금액과 무관)
DCA_THRESHOLDS = [10, 20, 30]

# 매수 추천 게이트: 풀링 백테스트가 지지할 때만 매수 후보로 표시
GATE = dict(horizon=3, min_n=30, min_excess_prob=0.55, min_median_excess=0.0)

# 매수 후보 표기 최소 안전마진(%). 백테스트 게이트 통과 + 이 값 이상일 때만 "매수 후보".
MIN_DISCOUNT_FOR_BUY = 10
BASELINE_THR = -999   # 요약표에서 "신호 필터 없이 전부 매수" 기준선
