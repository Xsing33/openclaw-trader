import logging
from dataclasses import dataclass

from config import settings
from config.instruments import CORRELATION_GROUPS

logger = logging.getLogger(__name__)


@dataclass
class TradeProposal:
    symbol: str
    side: str  # "buy" or "sell"
    notional: float  # dollar amount
    stop_loss_pct: float
    take_profit_pct: float
    confidence: float
    reasoning: str


class RiskManager:
    def __init__(self):
        self.peak_equity = 0.0
        self.daily_start_equity = 0.0
        self.trading_paused = False

    def update_equity_tracking(self, current_equity: float):
        self.peak_equity = max(self.peak_equity, current_equity)
        if self.daily_start_equity == 0.0:
            self.daily_start_equity = current_equity

    def reset_daily(self, current_equity: float):
        self.daily_start_equity = current_equity
        self.trading_paused = False

    def check_drawdown(self, current_equity: float) -> bool:
        """Returns True if trading should be paused due to drawdown."""
        if self.peak_equity == 0:
            return False
        drawdown = (self.peak_equity - current_equity) / self.peak_equity
        if drawdown >= settings.MAX_DRAWDOWN_PCT:
            logger.warning(f"Max drawdown hit: {drawdown:.1%}")
            self.trading_paused = True
            return True
        return False

    def check_daily_loss(self, current_equity: float) -> bool:
        """Returns True if daily loss limit exceeded."""
        if self.daily_start_equity == 0:
            return False
        daily_loss = (self.daily_start_equity - current_equity) / self.daily_start_equity
        if daily_loss >= settings.DAILY_LOSS_LIMIT_PCT:
            logger.warning(f"Daily loss limit hit: {daily_loss:.1%}")
            self.trading_paused = True
            return True
        return False

    def validate_trade(
        self,
        proposal: TradeProposal,
        portfolio_value: float,
        positions: dict[str, dict],
    ) -> tuple[bool, str]:
        """Validate a trade proposal against risk rules. Returns (approved, reason)."""
        if self.trading_paused:
            return False, "Trading paused due to risk limits"

        # Check position size limit
        max_notional = portfolio_value * settings.MAX_POSITION_PCT
        if proposal.notional > max_notional:
            proposal.notional = max_notional
            logger.info(f"Capped {proposal.symbol} to {max_notional:.2f}")

        # Check risk per trade
        risk_amount = proposal.notional * proposal.stop_loss_pct
        max_risk = portfolio_value * settings.MAX_RISK_PER_TRADE_PCT
        if risk_amount > max_risk:
            proposal.notional = max_risk / proposal.stop_loss_pct
            logger.info(f"Reduced {proposal.symbol} size for risk: {proposal.notional:.2f}")

        # Check correlation concentration
        if proposal.side == "buy":
            symbol_sector = None
            for sector, symbols in CORRELATION_GROUPS.items():
                if proposal.symbol in symbols:
                    symbol_sector = sector
                    break

            if symbol_sector:
                sector_exposure = sum(
                    pos.get("market_value", 0)
                    for sym, pos in positions.items()
                    if sym in CORRELATION_GROUPS.get(symbol_sector, [])
                )
                if (sector_exposure + proposal.notional) > portfolio_value * 0.5:
                    return False, f"Too much exposure to {symbol_sector}"

        # Check confidence threshold
        if proposal.confidence < settings.ML_CONFIDENCE_THRESHOLD:
            return False, f"Confidence {proposal.confidence:.2f} below threshold"

        return True, "Approved"
