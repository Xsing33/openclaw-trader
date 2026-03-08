import logging
import time
from datetime import datetime

from alpaca.data.timeframe import TimeFrame

from agent.decision_engine import DecisionEngine
from config import settings
from config.instruments import COMMODITY_ETFS
from data.market_data import MarketDataClient
from data.news_feed import NewsFeed
from execution.broker import Broker
from strategy.ml_signals import MLSignalGenerator
from strategy.risk_manager import RiskManager
from strategy.sentiment import SentimentAnalyzer

logger = logging.getLogger(__name__)


class TradingAgent:
    def __init__(self):
        self.broker = Broker()
        self.market_data = MarketDataClient()
        self.news_feed = NewsFeed()
        self.ml_signals = MLSignalGenerator()
        self.sentiment = SentimentAnalyzer()
        self.decision_engine = DecisionEngine()
        self.risk_manager = RiskManager()
        self.last_train_time = None

    def train_models(self):
        """Train ML models on historical data for all instruments."""
        logger.info("Training ML models...")
        historical = self.market_data.get_multi_historical(
            days=settings.ML_LOOKBACK_DAYS, timeframe=TimeFrame.Hour
        )
        for symbol, df in historical.items():
            accuracy = self.ml_signals.train(symbol, df)
            logger.info(f"  {symbol}: accuracy={accuracy:.3f}")
        self.last_train_time = datetime.now()

    def should_retrain(self) -> bool:
        if self.last_train_time is None:
            return True
        hours = (datetime.now() - self.last_train_time).total_seconds() / 3600
        return hours >= settings.ML_RETRAIN_INTERVAL_HOURS

    def run_cycle(self):
        """Execute one trading cycle."""
        # Check market hours
        if not self.broker.is_market_open():
            logger.info("Market closed, skipping cycle")
            return

        # Retrain if needed
        if self.should_retrain():
            self.train_models()

        # Get account state
        account = self.broker.get_account()
        positions = self.broker.get_positions()
        equity = account["equity"]

        self.risk_manager.update_equity_tracking(equity)

        # Check risk limits
        if self.risk_manager.check_drawdown(equity):
            logger.warning("Trading paused: max drawdown")
            return
        if self.risk_manager.check_daily_loss(equity):
            logger.warning("Trading paused: daily loss limit")
            return

        # Get ML signals
        historical = self.market_data.get_multi_historical(days=30, timeframe=TimeFrame.Hour)
        ml_signals = {}
        for symbol, df in historical.items():
            ml_signals[symbol] = self.ml_signals.predict(symbol, df)

        # Get sentiment
        articles = self.news_feed.get_commodity_news()
        sentiment = self.sentiment.analyze(articles)

        # Make decisions
        proposals = self.decision_engine.make_decisions(
            ml_signals, sentiment, equity, positions
        )

        # Execute approved trades
        for proposal in proposals:
            approved, reason = self.risk_manager.validate_trade(
                proposal, equity, positions
            )
            if not approved:
                logger.info(f"REJECTED {proposal.symbol} {proposal.side}: {reason}")
                continue

            logger.info(
                f"EXECUTING {proposal.side.upper()} {proposal.symbol} "
                f"${proposal.notional:.2f} | {proposal.reasoning}"
            )

            try:
                if proposal.side == "buy":
                    self.broker.buy(proposal.symbol, notional=proposal.notional)
                else:
                    self.broker.close_position(proposal.symbol)
            except Exception as e:
                logger.error(f"Order failed for {proposal.symbol}: {e}")

        # Log portfolio state
        account = self.broker.get_account()
        logger.info(
            f"Portfolio: equity=${account['equity']:.2f}, "
            f"cash=${account['cash']:.2f}, "
            f"positions={len(self.broker.get_positions())}"
        )

    def run(self):
        """Run the agent in a loop."""
        logger.info("Starting trading agent...")
        self.train_models()

        while True:
            try:
                self.run_cycle()
            except Exception as e:
                logger.error(f"Cycle error: {e}", exc_info=True)

            logger.info(f"Sleeping {settings.TRADING_INTERVAL_MINUTES} minutes...")
            time.sleep(settings.TRADING_INTERVAL_MINUTES * 60)
