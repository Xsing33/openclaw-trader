import logging

from config import settings
from config.instruments import COMMODITY_ETFS
from strategy.risk_manager import TradeProposal

logger = logging.getLogger(__name__)


class DecisionEngine:
    def make_decisions(
        self,
        ml_signals: dict[str, dict],
        sentiment: dict[str, dict],
        portfolio_value: float,
        positions: dict[str, dict],
    ) -> list[TradeProposal]:
        """Combine ML signals and sentiment to produce trade proposals."""
        proposals = []

        for symbol, etf_info in COMMODITY_ETFS.items():
            commodity = etf_info["commodity"]
            ml = ml_signals.get(symbol, {"signal": 0, "confidence": 0.0})
            sent = sentiment.get(commodity, {"sentiment": 0.0})

            # Weighted combination
            ml_score = ml["signal"] * ml["confidence"]
            sent_score = sent.get("sentiment", 0.0)
            combined = (
                settings.ML_SIGNAL_WEIGHT * ml_score
                + settings.SENTIMENT_WEIGHT * sent_score
            )

            confidence = (
                settings.ML_SIGNAL_WEIGHT * ml["confidence"]
                + settings.SENTIMENT_WEIGHT * abs(sent_score)
            )

            # Determine action
            has_position = symbol in positions

            if combined > 0.2 and not has_position:
                size = portfolio_value * min(confidence, settings.MAX_POSITION_PCT)
                proposals.append(
                    TradeProposal(
                        symbol=symbol,
                        side="buy",
                        notional=size,
                        stop_loss_pct=settings.STOP_LOSS_PCT,
                        take_profit_pct=settings.TAKE_PROFIT_PCT,
                        confidence=confidence,
                        reasoning=f"ML={ml_score:.2f}, sentiment={sent_score:.2f}, combined={combined:.2f}",
                    )
                )

            elif combined < -0.2 and has_position:
                pos = positions[symbol]
                proposals.append(
                    TradeProposal(
                        symbol=symbol,
                        side="sell",
                        notional=pos["market_value"],
                        stop_loss_pct=0,
                        take_profit_pct=0,
                        confidence=confidence,
                        reasoning=f"ML={ml_score:.2f}, sentiment={sent_score:.2f}, combined={combined:.2f}",
                    )
                )

            elif has_position:
                pos = positions[symbol]
                pl_pct = pos["unrealized_plpc"]

                if pl_pct <= -settings.STOP_LOSS_PCT:
                    proposals.append(
                        TradeProposal(
                            symbol=symbol,
                            side="sell",
                            notional=pos["market_value"],
                            stop_loss_pct=0,
                            take_profit_pct=0,
                            confidence=1.0,
                            reasoning=f"Stop loss triggered: {pl_pct:.1%}",
                        )
                    )
                elif pl_pct >= settings.TAKE_PROFIT_PCT:
                    proposals.append(
                        TradeProposal(
                            symbol=symbol,
                            side="sell",
                            notional=pos["market_value"],
                            stop_loss_pct=0,
                            take_profit_pct=0,
                            confidence=1.0,
                            reasoning=f"Take profit triggered: {pl_pct:.1%}",
                        )
                    )

        proposals.sort(key=lambda p: p.confidence, reverse=True)
        return proposals
