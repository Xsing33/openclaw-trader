import numpy as np


def sharpe_ratio(returns: np.ndarray, risk_free_rate: float = 0.0) -> float:
    excess = returns - risk_free_rate / 252
    if np.std(excess) == 0:
        return 0.0
    return float(np.mean(excess) / np.std(excess) * np.sqrt(252))


def max_drawdown(equity_curve: np.ndarray) -> float:
    peak = np.maximum.accumulate(equity_curve)
    drawdown = (peak - equity_curve) / peak
    return float(np.max(drawdown))


def win_rate(trades: list[dict]) -> float:
    sells = [t for t in trades if t.get("pl") is not None]
    if not sells:
        return 0.0
    wins = sum(1 for t in sells if t["pl"] > 0)
    return wins / len(sells)


def profit_factor(trades: list[dict]) -> float:
    sells = [t for t in trades if t.get("pl") is not None]
    gross_profit = sum(t["pl"] for t in sells if t["pl"] > 0)
    gross_loss = abs(sum(t["pl"] for t in sells if t["pl"] < 0))
    if gross_loss == 0:
        return float("inf") if gross_profit > 0 else 0.0
    return gross_profit / gross_loss
