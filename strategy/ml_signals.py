import logging
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import accuracy_score
from xgboost import XGBClassifier

from config import settings
from data.indicators import compute_indicators

logger = logging.getLogger(__name__)

MODELS_DIR = Path(__file__).parent.parent / "models"
MODELS_DIR.mkdir(exist_ok=True)

FEATURE_COLS = [
    "rsi", "macd", "macd_signal", "macd_hist", "adx",
    "stoch_k", "stoch_d", "bb_width", "atr",
    "volume_ratio", "returns", "price_momentum",
]


class MLSignalGenerator:
    def __init__(self):
        self.models: dict[str, XGBClassifier] = {}

    def _make_labels(self, df: pd.DataFrame, horizon: int = 5, threshold: float = 0.005) -> pd.Series:
        """Create target labels: 1=buy, 0=hold, -1=sell based on future returns."""
        future_return = df["close"].shift(-horizon) / df["close"] - 1
        labels = pd.Series(0, index=df.index)
        labels[future_return > threshold] = 1
        labels[future_return < -threshold] = -1
        return labels

    def train(self, symbol: str, df: pd.DataFrame) -> float:
        """Train model on historical data. Returns validation accuracy."""
        df = compute_indicators(df)
        df["target"] = self._make_labels(df)
        df.dropna(inplace=True)

        if len(df) < 100:
            logger.warning(f"{symbol}: Not enough data to train ({len(df)} rows)")
            return 0.0

        X = df[FEATURE_COLS]
        y = df["target"]

        # Map labels: -1->0, 0->1, 1->2 for XGBoost multi-class
        y_mapped = y + 1

        tscv = TimeSeriesSplit(n_splits=3)
        scores = []
        model = None

        for train_idx, val_idx in tscv.split(X):
            X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
            y_train, y_val = y_mapped.iloc[train_idx], y_mapped.iloc[val_idx]

            model = XGBClassifier(
                n_estimators=200,
                max_depth=4,
                learning_rate=0.05,
                objective="multi:softprob",
                num_class=3,
                use_label_encoder=False,
                eval_metric="mlogloss",
                verbosity=0,
            )
            model.fit(X_train, y_train)
            preds = model.predict(X_val)
            scores.append(accuracy_score(y_val, preds))

        self.models[symbol] = model
        avg_score = np.mean(scores)
        logger.info(f"{symbol}: Trained ML model, avg accuracy={avg_score:.3f}")

        # Save using XGBoost's native JSON format (safe, no pickle)
        model_path = MODELS_DIR / f"{symbol}_model.json"
        model.save_model(str(model_path))

        return avg_score

    def predict(self, symbol: str, df: pd.DataFrame) -> dict:
        """Generate signal for a symbol. Returns {signal: -1/0/1, confidence: float}."""
        if symbol not in self.models:
            model_path = MODELS_DIR / f"{symbol}_model.json"
            if model_path.exists():
                model = XGBClassifier()
                model.load_model(str(model_path))
                self.models[symbol] = model
            else:
                return {"signal": 0, "confidence": 0.0}

        df = compute_indicators(df)
        if df.empty:
            return {"signal": 0, "confidence": 0.0}

        latest = df[FEATURE_COLS].iloc[[-1]]
        model = self.models[symbol]

        proba = model.predict_proba(latest)[0]  # [sell, hold, buy]
        pred = int(model.predict(latest)[0]) - 1  # Map back: 0->-1, 1->0, 2->1
        confidence = float(max(proba))

        return {"signal": pred, "confidence": confidence}
