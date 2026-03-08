import argparse
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("trading.log"),
    ],
)

logger = logging.getLogger(__name__)


def run_agent():
    from agent.trading_agent import TradingAgent

    agent = TradingAgent()
    agent.run()


def run_backtest():
    from alpaca.data.timeframe import TimeFrame

    from backtest.backtester import Backtester
    from config.instruments import COMMODITY_ETFS
    from data.market_data import MarketDataClient

    market_data = MarketDataClient()
    backtester = Backtester(initial_capital=100.0)

    logger.info("Running backtest on all commodity ETFs...")
    results = {}
    for symbol in COMMODITY_ETFS:
        logger.info(f"\n--- Backtesting {symbol} ---")
        try:
            df = market_data.get_historical_bars(symbol, days=365, timeframe=TimeFrame.Hour)
            result = backtester.run(symbol, df)
            results[symbol] = result
        except Exception as e:
            logger.error(f"Backtest failed for {symbol}: {e}")

    # Summary
    logger.info("\n=== BACKTEST SUMMARY ===")
    for symbol, r in results.items():
        logger.info(
            f"{symbol}: return={r.total_return:+.1%}, sharpe={r.sharpe_ratio:.2f}, "
            f"max_dd={r.max_drawdown:.1%}, win_rate={r.win_rate:.0%}, trades={r.total_trades}"
        )


def show_status():
    from execution.broker import Broker

    broker = Broker()
    account = broker.get_account()
    positions = broker.get_positions()

    print(f"\nAccount Equity: ${account['equity']:.2f}")
    print(f"Cash:           ${account['cash']:.2f}")
    print(f"Buying Power:   ${account['buying_power']:.2f}")
    print(f"\nPositions ({len(positions)}):")
    for sym, pos in positions.items():
        print(
            f"  {sym}: {pos['qty']} shares @ ${pos['avg_entry']:.2f} "
            f"(current: ${pos['current_price']:.2f}, P/L: ${pos['unrealized_pl']:.2f})"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Commodity Trading Agent")
    parser.add_argument("command", choices=["trade", "backtest", "status"], help="Command to run")
    args = parser.parse_args()

    if args.command == "trade":
        run_agent()
    elif args.command == "backtest":
        run_backtest()
    elif args.command == "status":
        show_status()
