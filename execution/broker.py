import logging
from enum import Enum

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, OrderType, TimeInForce
from alpaca.trading.requests import (
    LimitOrderRequest,
    MarketOrderRequest,
    StopLossRequest,
    TakeProfitRequest,
    TrailingStopOrderRequest,
)

from config import settings

logger = logging.getLogger(__name__)


class OrderResult:
    def __init__(self, order_id: str, symbol: str, side: str, qty: float, status: str):
        self.order_id = order_id
        self.symbol = symbol
        self.side = side
        self.qty = qty
        self.status = status


class Broker:
    def __init__(self):
        self.client = TradingClient(
            settings.ALPACA_API_KEY,
            settings.ALPACA_SECRET_KEY,
            paper=settings.ALPACA_PAPER,
        )

    def get_account(self) -> dict:
        account = self.client.get_account()
        return {
            "equity": float(account.equity),
            "cash": float(account.cash),
            "buying_power": float(account.buying_power),
            "portfolio_value": float(account.portfolio_value),
        }

    def get_positions(self) -> dict[str, dict]:
        positions = self.client.get_all_positions()
        result = {}
        for p in positions:
            result[p.symbol] = {
                "qty": float(p.qty),
                "avg_entry": float(p.avg_entry_price),
                "current_price": float(p.current_price),
                "market_value": float(p.market_value),
                "unrealized_pl": float(p.unrealized_pl),
                "unrealized_plpc": float(p.unrealized_plpc),
            }
        return result

    def buy(self, symbol: str, notional: float | None = None, qty: float | None = None) -> OrderResult:
        """Place a market buy order. Use notional for dollar amount, qty for shares."""
        params = {
            "symbol": symbol,
            "side": OrderSide.BUY,
            "type": OrderType.MARKET,
            "time_in_force": TimeInForce.DAY,
        }
        if notional is not None:
            params["notional"] = round(notional, 2)
        elif qty is not None:
            params["qty"] = qty
        else:
            raise ValueError("Must specify notional or qty")

        order = self.client.submit_order(MarketOrderRequest(**params))
        logger.info(f"BUY {symbol}: {order.id} status={order.status}")
        return OrderResult(str(order.id), symbol, "buy", float(order.qty or 0), str(order.status))

    def sell(self, symbol: str, qty: float | None = None, notional: float | None = None) -> OrderResult:
        """Place a market sell order."""
        params = {
            "symbol": symbol,
            "side": OrderSide.SELL,
            "type": OrderType.MARKET,
            "time_in_force": TimeInForce.DAY,
        }
        if qty is not None:
            params["qty"] = qty
        elif notional is not None:
            params["notional"] = round(notional, 2)
        else:
            raise ValueError("Must specify notional or qty")

        order = self.client.submit_order(MarketOrderRequest(**params))
        logger.info(f"SELL {symbol}: {order.id} status={order.status}")
        return OrderResult(str(order.id), symbol, "sell", float(order.qty or 0), str(order.status))

    def close_position(self, symbol: str) -> OrderResult:
        """Close an entire position."""
        order = self.client.close_position(symbol)
        logger.info(f"CLOSE {symbol}: {order.id}")
        return OrderResult(str(order.id), symbol, "sell", float(order.qty or 0), str(order.status))

    def close_all_positions(self):
        """Liquidate all positions."""
        self.client.close_all_positions(cancel_orders=True)
        logger.info("Closed all positions")

    def is_market_open(self) -> bool:
        clock = self.client.get_clock()
        return clock.is_open
