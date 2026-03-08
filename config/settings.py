import os
from dotenv import load_dotenv

load_dotenv()

# Alpaca
ALPACA_API_KEY = os.getenv("ALPACA_API_KEY", "")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "")
ALPACA_PAPER = os.getenv("ALPACA_PAPER", "true").lower() == "true"
ALPACA_BASE_URL = "https://paper-api.alpaca.markets" if ALPACA_PAPER else "https://api.alpaca.markets"

# Alpha Vantage
ALPHA_VANTAGE_KEY = os.getenv("ALPHA_VANTAGE_KEY", "")

# Anthropic
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# NewsAPI
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

# Trading parameters
TRADING_INTERVAL_MINUTES = 15
MAX_POSITION_PCT = 0.25  # Max 25% of portfolio in one position
MAX_RISK_PER_TRADE_PCT = 0.02  # Risk max 2% of portfolio per trade
MAX_DRAWDOWN_PCT = 0.10  # Pause at 10% drawdown from peak
DAILY_LOSS_LIMIT_PCT = 0.05  # Stop trading at 5% daily loss
STOP_LOSS_PCT = 0.03  # 3% stop loss per position
TAKE_PROFIT_PCT = 0.05  # 5% take profit per position

# ML model
ML_LOOKBACK_DAYS = 60
ML_RETRAIN_INTERVAL_HOURS = 24
ML_CONFIDENCE_THRESHOLD = 0.6

# Sentiment
SENTIMENT_WEIGHT = 0.3
ML_SIGNAL_WEIGHT = 0.7
