import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from config import settings
from data.indicators import compute_indicators
from strategy.ml_signals import MLSignalGenerator, FEATURE_COLS

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    total_return: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    total_trades: int = 0
    equity_curve: list = field(default_factory=list)


class Backtester:
    def __init__(self, initial_capital: float = 100.0):
        self.initial_capital = initial_capital

    def run(self, symbol: str, df: pd.DataFrame, train_pct: float = 0.6) -> BacktestResult:
        """Backtest ML strategy on historical data."""
        df = compute_indicators(df)
        if len(df) < 200:
            logger.warning(f"Not enough data for backtest ({len(df)} rows)")
            return BacktestResult()

        # Split train/test
        split = int(len(df) * train_pct)
        train_df = df.iloc[:split]
        test_df = df.iloc[split:].copy()

        # Train model
        ml = MLSignalGenerator()
        accuracy = ml.train(symbol, train_df)
        logger.info(f"Train accuracy: {accuracy:.3f}")

        # Simulate trading on test set
        cash = self.initial_capital
        position_qty = 0.0
        position_avg_price = 0.0
        equity_curve = []
        trades = []

        for i in range(len(test_df)):
            row = test_df.iloc[i]
            price = row["close"]

            # Current equity
            equity = cash + position_qty * price
            equity_curve.append(equity)

            # Get signal from model (use data up to this point)
            lookback = test_df.iloc[max(0, i - 50) : i + 1]
            if len(lookback) < 20:
                continue

            signal = ml.predict(symbol, lookback)

            # Execute trades
            if signal["signal"] == 1 and signal["confidence"] > settings.ML_CONFIDENCE_THRESHOLD and position_qty == 0:
                # Buy — use configurable position sizing
                invest = cash * settings.MAX_POSITION_PCT
                qty = invest / price
                position_qty = qty
                position_avg_price = price
                cash -= invest
                trades.append({"side": "buy", "price": price, "qty": qty})

            elif signal["signal"] == -1 and position_qty > 0:
                # Sell
                proceeds = position_qty * price
                pl = proceeds - (position_qty * position_avg_price)
                cash += proceeds
                trades.append({"side": "sell", "price": price, "qty": position_qty, "pl": pl})
                position_qty = 0
                position_avg_price = 0

            # Stop loss / take profit
            elif position_qty > 0:
                pl_pct = (price - position_avg_price) / position_avg_price
                if pl_pct <= -settings.STOP_LOSS_PCT or pl_pct >= settings.TAKE_PROFIT_PCT:
                    proceeds = position_qty * price
                    pl = proceeds - (position_qty * position_avg_price)
                    cash += proceeds
                    trigger = "stop_loss" if pl_pct < 0 else "take_profit"
                    trades.append({"side": "sell", "price": price, "qty": position_qty, "pl": pl, "trigger": trigger})
                    position_qty = 0
                    position_avg_price = 0

        # Final equity
        final_equity = cash + position_qty * test_df.iloc[-1]["close"]
        equity_curve.append(final_equity)

        # Calculate metrics
        equity_arr = np.array(equity_curve)
        returns = np.diff(equity_arr) / equity_arr[:-1]

        total_return = (final_equity - self.initial_capital) / self.initial_capital
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0
        peak = np.maximum.accumulate(equity_arr)
        drawdown = (peak - equity_arr) / peak
        max_drawdown = float(np.max(drawdown))

        sell_trades = [t for t in trades if t["side"] == "sell" and "pl" in t]
        wins = sum(1 for t in sell_trades if t["pl"] > 0)
        win_rate = wins / len(sell_trades) if sell_trades else 0

        result = BacktestResult(
            total_return=total_return,
            sharpe_ratio=sharpe,
            max_drawdown=max_drawdown,
            win_rate=win_rate,
            total_trades=len(sell_trades),
            equity_curve=equity_curve,
        )

        logger.info(
            f"Backtest {symbol}: return={total_return:.1%}, sharpe={sharpe:.2f}, "
            f"max_dd={max_drawdown:.1%}, win_rate={win_rate:.1%}, trades={len(sell_trades)}"
        )
        return result
