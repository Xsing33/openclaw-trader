import pandas as pd
import ta


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add technical indicators to a DataFrame with OHLCV columns."""
    df = df.copy()

    # Trend
    df["sma_20"] = ta.trend.sma_indicator(df["close"], window=20)
    df["ema_12"] = ta.trend.ema_indicator(df["close"], window=12)
    df["ema_26"] = ta.trend.ema_indicator(df["close"], window=26)
    macd = ta.trend.MACD(df["close"])
    df["macd"] = macd.macd()
    df["macd_signal"] = macd.macd_signal()
    df["macd_hist"] = macd.macd_diff()
    df["adx"] = ta.trend.adx(df["high"], df["low"], df["close"])

    # Momentum
    df["rsi"] = ta.momentum.rsi(df["close"], window=14)
    stoch = ta.momentum.StochasticOscillator(df["high"], df["low"], df["close"])
    df["stoch_k"] = stoch.stoch()
    df["stoch_d"] = stoch.stoch_signal()

    # Volatility
    bb = ta.volatility.BollingerBands(df["close"])
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_width"] = bb.bollinger_wband()
    df["atr"] = ta.volatility.average_true_range(df["high"], df["low"], df["close"])

    # Volume
    df["volume_sma"] = df["volume"].rolling(window=20).mean()
    df["volume_ratio"] = df["volume"] / df["volume_sma"]

    # Price features
    df["returns"] = df["close"].pct_change()
    df["log_returns"] = pd.Series(
        __import__("numpy").log(df["close"] / df["close"].shift(1)),
        index=df.index,
    )
    df["price_momentum"] = df["close"] / df["close"].shift(10) - 1

    df.dropna(inplace=True)
    return df
