import logging
from datetime import datetime, timedelta

import pandas as pd
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockLatestBarRequest
from alpaca.data.timeframe import TimeFrame

from config import settings
from config.instruments import COMMODITY_ETFS

logger = logging.getLogger(__name__)


class MarketDataClient:
    def __init__(self):
        self.client = StockHistoricalDataClient(
            settings.ALPACA_API_KEY, settings.ALPACA_SECRET_KEY
        )
        self.symbols = list(COMMODITY_ETFS.keys())

    def get_historical_bars(
        self, symbol: str, days: int = 60, timeframe: TimeFrame = TimeFrame.Hour
    ) -> pd.DataFrame:
        request = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=timeframe,
            start=datetime.now() - timedelta(days=days),
            end=datetime.now(),
        )
        bars = self.client.get_stock_bars(request)
        df = bars.df
        if isinstance(df.index, pd.MultiIndex):
            df = df.droplevel("symbol")
        df.index = pd.to_datetime(df.index)
        return df

    def get_latest_bars(self) -> dict[str, dict]:
        request = StockLatestBarRequest(symbol_or_symbols=self.symbols)
        bars = self.client.get_stock_latest_bar(request)
        result = {}
        for symbol, bar in bars.items():
            result[symbol] = {
                "open": float(bar.open),
                "high": float(bar.high),
                "low": float(bar.low),
                "close": float(bar.close),
                "volume": float(bar.volume),
                "timestamp": bar.timestamp,
            }
        return result

    def get_multi_historical(
        self, days: int = 60, timeframe: TimeFrame = TimeFrame.Hour
    ) -> dict[str, pd.DataFrame]:
        request = StockBarsRequest(
            symbol_or_symbols=self.symbols,
            timeframe=timeframe,
            start=datetime.now() - timedelta(days=days),
            end=datetime.now(),
        )
        bars = self.client.get_stock_bars(request)
        df = bars.df
        result = {}
        for symbol in self.symbols:
            try:
                symbol_df = df.loc[symbol].copy()
                symbol_df.index = pd.to_datetime(symbol_df.index)
                result[symbol] = symbol_df
            except KeyError:
                logger.warning(f"No data for {symbol}")
        return result
