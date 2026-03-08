# OpenClaw Autonomous Trading Agent — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the existing custom Python trading bot with a fully autonomous OpenClaw-based portfolio manager that trades live via Alpaca, learns from its own trade history, and is controlled via Slack.

**Architecture:** OpenClaw runs as a systemd daemon on Ubuntu VPS. Skills are folder-based (SKILL.md + Python scripts). The agent loop is driven by a heartbeat (every 90 min during market hours) plus an end-of-day cron job. Memory is file-based Markdown written by both the agent and skill scripts. MiniMax M2.5 via OpenRouter is the LLM throughout.

**Tech Stack:** OpenClaw (latest), Python 3.11+, alpaca-py, requests, ta (technicals), python-dotenv, Slack Socket Mode (xoxb + xapp tokens), OpenRouter API (OpenAI-compatible), Ubuntu 22.04+, systemd, Tailscale

---

## Pre-Flight Checklist

Before starting, have these ready:
- Alpaca live account API key + secret (trading permissions only — no ACH)
- OpenRouter API key with MiniMax M2.5 access
- Alpha Vantage API key (free tier)
- NewsAPI key (free tier)
- Slack workspace (free) with a Bot App created at api.slack.com:
  - Socket Mode enabled
  - Bot User OAuth Token (`xoxb-...`)
  - App-Level Token (`xapp-...`) with `connections:write` scope
  - Bot scopes: `chat:write`, `im:history`, `im:read`, `channels:history`
- Ubuntu VPS with Tailscale installed and connected

---

## Task 1: Install OpenClaw on VPS

**Files:**
- Create: `~/.openclaw/openclaw.json`
- Create: `/etc/systemd/system/openclaw.service`

**Step 1: SSH into VPS via Tailscale and install OpenClaw**

```bash
ssh your-vps-tailscale-hostname
curl -fsSL https://install.openclaw.ai | bash
# or if that URL doesn't resolve, check https://github.com/openclaw/openclaw for install instructions
openclaw --version
```

Expected: version string printed.

**Step 2: Create the workspace directory structure**

```bash
mkdir -p ~/.openclaw/workspace/memory
mkdir -p ~/.openclaw/workspace/skills
touch ~/.openclaw/workspace/MEMORY.md
touch ~/.openclaw/workspace/HEARTBEAT.md
```

**Step 3: Create openclaw.json**

Create `~/.openclaw/openclaw.json`:

```json5
{
  env: {
    OPENROUTER_API_KEY: "your-openrouter-key",
    ALPACA_API_KEY: "your-alpaca-key",
    ALPACA_SECRET_KEY: "your-alpaca-secret",
    ALPHA_VANTAGE_KEY: "your-alpha-vantage-key",
    NEWS_API_KEY: "your-newsapi-key"
  },

  agents: {
    defaults: {
      workspace: "/home/trader/.openclaw/workspace",
      model: {
        primary: "minimax/minimax-m2.5"
      }
    }
  },

  channels: {
    slack: {
      enabled: true,
      mode: "socket",
      botToken: "xoxb-your-bot-token",
      appToken: "xapp-your-app-token",
      dmPolicy: "allowlist",
      allowFrom: ["YOUR_SLACK_USER_ID"]
    }
  },

  gateway: {
    port: 18789,
    auth: {
      token: "generate-a-random-token-here"
    },
    logging: {
      redactSensitive: true
    }
  },

  session: {
    dmScope: "per-channel-peer",
    reset: {
      mode: "daily"
    }
  },

  heartbeat: {
    every: "90m",
    target: "slack"
  },

  skills: {
    entries: {
      "trading-market-data": { enabled: true },
      "trading-news-sentiment": { enabled: true },
      "trading-instrument-scanner": { enabled: true },
      "trading-portfolio-state": { enabled: true },
      "trading-execution": { enabled: true },
      "trading-journal": { enabled: true },
      "trading-reflection": { enabled: true },
      "exec": { enabled: false },
      "computer": { enabled: false }
    }
  },

  sandbox: {
    mode: "non-main"
  }
}
```

**Step 4: Lock down the config file**

```bash
chmod 600 ~/.openclaw/openclaw.json
```

**Step 5: Create systemd service**

Create `/etc/systemd/system/openclaw.service`:

```ini
[Unit]
Description=OpenClaw Trading Agent
After=network.target tailscaled.service
Wants=tailscaled.service

[Service]
Type=simple
User=trader
WorkingDirectory=/home/trader
ExecStart=/usr/local/bin/openclaw start --gateway
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal
SyslogIdentifier=openclaw
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

**Step 6: Enable service (don't start yet — skills aren't written)**

```bash
sudo systemctl daemon-reload
sudo systemctl enable openclaw
```

**Commit:**
```bash
# On local machine — commit the config templates (not the actual secrets)
git add docs/plans/
git commit -m "feat: add openclaw implementation plan and design docs"
```

---

## Task 2: Write the HEARTBEAT.md and MEMORY.md seed files

**Files:**
- Modify: `~/.openclaw/workspace/HEARTBEAT.md`
- Modify: `~/.openclaw/workspace/MEMORY.md`

**Step 1: Write HEARTBEAT.md**

This is what drives the 90-minute trading cycle. Write to `~/.openclaw/workspace/HEARTBEAT.md`:

```markdown
You are an autonomous commodities portfolio manager trading real money via Alpaca.

## Your Identity
- You manage a portfolio starting at ~$100, growing over time
- You trade US-listed instruments: commodity ETFs, commodity-related stocks, ADRs
- You make a maximum of 5 trades per day — quality over quantity
- You are fully autonomous: no human approves individual trades
- Your goal: maximize risk-adjusted returns over time

## Every Heartbeat (during market hours 9:30 AM – 4:00 PM ET only)

1. Run the `portfolio-state` script to check current equity, positions, P&L
2. Check if trading is paused (look for `TRADING_PAUSED` in MEMORY.md) — if so, reply HEARTBEAT_OK
3. Check daily trade count (look in today's memory file) — if 5+ trades already made, reply HEARTBEAT_OK
4. Check drawdown: if equity is 15% or more below the peak recorded in MEMORY.md, pause trading, alert Slack, reply HEARTBEAT_OK
5. Check daily loss: if today's P&L is -5% or worse, pause trading until tomorrow, reply HEARTBEAT_OK
6. Run `instrument-scanner` to identify current opportunities
7. Run `news-sentiment` to get market context
8. Search memory for: recent trade outcomes, strategy notes, instrument-specific observations
9. Reason carefully: given what I know, what should I do right now? Consider:
   - What has worked recently vs what hasn't
   - Current portfolio exposure and concentration
   - News sentiment alignment with technical signals
   - Risk: never put more than 25% of portfolio in one position
10. If you decide to trade: run `trade-execution` for each trade, then log to journal
11. Post a brief update to Slack: what you did and why (or "no trades — [reason]")
12. If nothing to do, reply HEARTBEAT_OK

## Portfolio Size Constraints
- Under $1,000: fractional ETF positions only (GLD, SLV, USO, UNG, DBA, PDBC, CORN, WEAT, EWJ, IAU)
- $1,000–$10,000: ETFs + commodity stocks (miners, energy companies)
- Over $10,000: revisit derivatives — do not trade options/futures below this threshold

## Core Instruments to Monitor
GLD (gold), SLV (silver), USO (oil), UNG (natural gas), DBA (agriculture),
PDBC (diversified commodities), CORN, WEAT, SOYB (grains),
EWJ (Japan), GXG, ECH (EM commodity exposure),
FCX (copper/mining), NEM, GOLD (gold miners)

## If market is closed
Reply HEARTBEAT_OK immediately.
```

**Step 2: Write MEMORY.md seed**

Write to `~/.openclaw/workspace/MEMORY.md`:

```markdown
# Trading Agent Memory

## Account
- Broker: Alpaca (live trading)
- Starting equity: $100.00
- Peak equity recorded: $100.00
- Trading status: ACTIVE

## Strategy Notes
- Starting fresh. No trade history yet.
- Focus on liquid commodity ETFs with clear technical setups.
- Prefer trades where news sentiment and price action align.
- Keep positions small given starting capital.

## Instrument Notes
(populated over time by self-reflection)

## Important Rules
- MAX 5 trades per day
- MAX 25% of portfolio per position
- Halt if equity drops 15% from peak
- Pause day if daily loss exceeds 5%
- No futures or options under $10,000 portfolio value
```

**No commit needed — these are runtime files on the VPS, not in the git repo.**

---

## Task 3: market-data skill

**Files:**
- Create: `~/.openclaw/workspace/skills/trading-market-data/SKILL.md`
- Create: `~/.openclaw/workspace/skills/trading-market-data/scripts/get_market_data.py`

**Step 1: Create SKILL.md**

```markdown
---
name: trading-market-data
description: Fetch OHLCV price data and technical indicators for a given symbol
metadata:
  openclaw:
    requires:
      bins: ["python3"]
      env: ["ALPACA_API_KEY", "ALPACA_SECRET_KEY"]
---

## Instructions

When you need price data or technical indicators for a symbol, run:

```
python3 scripts/get_market_data.py --symbol GLD --days 30
```

The script returns JSON with: recent OHLCV bars, current price, RSI(14), EMA(20), EMA(50), MACD signal, volume trend, and a simple momentum score (0-100).

Use this to assess whether a symbol has a bullish or bearish technical setup.
```

**Step 2: Create get_market_data.py**

```python
#!/usr/bin/env python3
"""Fetch OHLCV + technicals for a symbol via Alpaca Data API."""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

import pandas as pd
import requests

ALPACA_KEY = os.environ["ALPACA_API_KEY"]
ALPACA_SECRET = os.environ["ALPACA_SECRET_KEY"]
BASE_URL = "https://data.alpaca.markets/v2"

HEADERS = {
    "APCA-API-KEY-ID": ALPACA_KEY,
    "APCA-API-SECRET-KEY": ALPACA_SECRET,
}


def get_bars(symbol: str, days: int) -> pd.DataFrame:
    end = datetime.utcnow()
    start = end - timedelta(days=days)
    resp = requests.get(
        f"{BASE_URL}/stocks/{symbol}/bars",
        headers=HEADERS,
        params={
            "timeframe": "1Hour",
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "limit": 1000,
            "feed": "iex",
        },
        timeout=10,
    )
    resp.raise_for_status()
    bars = resp.json().get("bars", [])
    if not bars:
        return pd.DataFrame()
    df = pd.DataFrame(bars)
    df["t"] = pd.to_datetime(df["t"])
    df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
    return df.set_index("t").sort_index()


def compute_technicals(df: pd.DataFrame) -> dict:
    if len(df) < 50:
        return {"error": "insufficient data"}

    close = df["close"]

    # RSI(14)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = float((100 - 100 / (1 + rs)).iloc[-1])

    # EMA
    ema20 = float(close.ewm(span=20).mean().iloc[-1])
    ema50 = float(close.ewm(span=50).mean().iloc[-1])

    # MACD
    macd_line = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    signal_line = macd_line.ewm(span=9).mean()
    macd_val = float(macd_line.iloc[-1])
    macd_signal = float(signal_line.iloc[-1])
    macd_histogram = macd_val - macd_signal

    # Volume trend (20-period avg vs 5-period avg)
    vol_avg_20 = float(df["volume"].rolling(20).mean().iloc[-1])
    vol_avg_5 = float(df["volume"].rolling(5).mean().iloc[-1])
    volume_surge = vol_avg_5 / vol_avg_20 if vol_avg_20 > 0 else 1.0

    current_price = float(close.iloc[-1])
    price_vs_ema20 = (current_price - ema20) / ema20

    # Momentum score 0–100
    score = 50
    if rsi > 50:
        score += min((rsi - 50) * 0.5, 20)
    else:
        score -= min((50 - rsi) * 0.5, 20)
    if current_price > ema20 > ema50:
        score += 15
    elif current_price < ema20 < ema50:
        score -= 15
    if macd_histogram > 0:
        score += 10
    else:
        score -= 10
    score = max(0, min(100, score))

    return {
        "current_price": round(current_price, 4),
        "rsi_14": round(rsi, 2),
        "ema_20": round(ema20, 4),
        "ema_50": round(ema50, 4),
        "macd": round(macd_val, 6),
        "macd_signal": round(macd_signal, 6),
        "macd_histogram": round(macd_histogram, 6),
        "volume_surge_ratio": round(volume_surge, 2),
        "price_vs_ema20_pct": round(price_vs_ema20 * 100, 2),
        "momentum_score": round(score, 1),
        "bullish": score >= 60,
        "bearish": score <= 40,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()

    try:
        df = get_bars(args.symbol, args.days)
        if df.empty:
            print(json.dumps({"error": f"no data for {args.symbol}"}))
            sys.exit(1)
        technicals = compute_technicals(df)
        technicals["symbol"] = args.symbol
        technicals["bars_fetched"] = len(df)
        print(json.dumps(technicals))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
```

**Step 3: Install dependencies**

```bash
pip3 install alpaca-py pandas ta requests --quiet
```

**Step 4: Smoke test**

```bash
cd ~/.openclaw/workspace/skills/trading-market-data
ALPACA_API_KEY=your-key ALPACA_SECRET_KEY=your-secret \
  python3 scripts/get_market_data.py --symbol GLD --days 30
```

Expected: JSON with `current_price`, `rsi_14`, `momentum_score`, etc.

---

## Task 4: news-sentiment skill

**Files:**
- Create: `~/.openclaw/workspace/skills/trading-news-sentiment/SKILL.md`
- Create: `~/.openclaw/workspace/skills/trading-news-sentiment/scripts/get_news.py`

**Step 1: Create SKILL.md**

```markdown
---
name: trading-news-sentiment
description: Fetch recent commodity and market news headlines and return them for sentiment analysis
metadata:
  openclaw:
    requires:
      bins: ["python3"]
      env: ["NEWS_API_KEY"]
---

## Instructions

To get recent news relevant to commodities and markets, run:

```
python3 scripts/get_news.py --topics "gold,silver,oil,commodities,Fed,inflation"
```

The script returns a JSON list of recent headlines with source and published time.
Read the headlines and assess: overall market sentiment (bullish/bearish/neutral),
and which specific commodities have positive or negative news momentum.
```

**Step 2: Create get_news.py**

```python
#!/usr/bin/env python3
"""Fetch recent commodity news headlines from NewsAPI."""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

import requests

NEWS_API_KEY = os.environ["NEWS_API_KEY"]


def fetch_headlines(topics: list[str]) -> list[dict]:
    query = " OR ".join(f'"{t}"' for t in topics)
    from_date = (datetime.utcnow() - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    resp = requests.get(
        "https://newsapi.org/v2/everything",
        params={
            "q": query,
            "from": from_date,
            "sortBy": "publishedAt",
            "language": "en",
            "pageSize": 30,
            "apiKey": NEWS_API_KEY,
        },
        timeout=10,
    )
    resp.raise_for_status()
    articles = resp.json().get("articles", [])

    return [
        {
            "title": a["title"],
            "source": a["source"]["name"],
            "published": a["publishedAt"],
            "description": a.get("description", ""),
        }
        for a in articles
        if a.get("title") and "[Removed]" not in a.get("title", "")
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--topics", default="gold,silver,oil,commodities,inflation,Fed")
    args = parser.parse_args()

    topics = [t.strip() for t in args.topics.split(",")]

    try:
        headlines = fetch_headlines(topics)
        print(json.dumps({"count": len(headlines), "headlines": headlines}))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
```

**Step 3: Smoke test**

```bash
cd ~/.openclaw/workspace/skills/trading-news-sentiment
NEWS_API_KEY=your-key python3 scripts/get_news.py
```

Expected: JSON with `count` and array of `headlines`.

---

## Task 5: instrument-scanner skill

**Files:**
- Create: `~/.openclaw/workspace/skills/trading-instrument-scanner/SKILL.md`
- Create: `~/.openclaw/workspace/skills/trading-instrument-scanner/scripts/scan_instruments.py`

**Step 1: Create SKILL.md**

```markdown
---
name: trading-instrument-scanner
description: Scan the commodity ETF universe and return momentum scores and technicals for all instruments
metadata:
  openclaw:
    requires:
      bins: ["python3"]
      env: ["ALPACA_API_KEY", "ALPACA_SECRET_KEY"]
---

## Instructions

To scan all instruments in the commodity universe, run:

```
python3 scripts/scan_instruments.py
```

Returns a ranked JSON list of instruments sorted by momentum score (highest first).
Use this to identify which instruments are showing the strongest setups today.
For any instrument scoring above 65 (bullish) or below 35 (bearish), investigate further
using the market-data skill for detailed analysis.
```

**Step 2: Create scan_instruments.py**

```python
#!/usr/bin/env python3
"""Scan commodity ETF universe and rank by momentum."""
import json
import os
import sys
import time
from datetime import datetime, timedelta

import pandas as pd
import requests

ALPACA_KEY = os.environ["ALPACA_API_KEY"]
ALPACA_SECRET = os.environ["ALPACA_SECRET_KEY"]
BASE_URL = "https://data.alpaca.markets/v2"
HEADERS = {
    "APCA-API-KEY-ID": ALPACA_KEY,
    "APCA-API-SECRET-KEY": ALPACA_SECRET,
}

UNIVERSE = [
    # Core commodity ETFs
    "GLD", "IAU",        # Gold
    "SLV", "SIVR",       # Silver
    "USO", "UCO",        # Oil
    "UNG",               # Natural gas
    "DBA",               # Agriculture broad
    "PDBC", "DJP",       # Diversified commodities
    "CORN", "WEAT", "SOYB",  # Grains
    # Commodity equities
    "FCX",               # Copper/mining
    "NEM", "GOLD",       # Gold miners
    "XLE", "XOP",        # Energy
    # International
    "EWJ",               # Japan
    "GXC",               # China (EM commodity demand)
]


def get_snapshot(symbol: str) -> dict | None:
    """Get latest bar + 30-day history for a symbol."""
    end = datetime.utcnow()
    start = end - timedelta(days=35)
    try:
        resp = requests.get(
            f"{BASE_URL}/stocks/{symbol}/bars",
            headers=HEADERS,
            params={
                "timeframe": "1Hour",
                "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "limit": 500,
                "feed": "iex",
            },
            timeout=10,
        )
        resp.raise_for_status()
        bars = resp.json().get("bars", [])
        if len(bars) < 30:
            return None
        df = pd.DataFrame(bars)
        df["t"] = pd.to_datetime(df["t"])
        df = df.rename(columns={"c": "close", "v": "volume"})
        close = df["close"]

        # Quick momentum score
        ema20 = float(close.ewm(span=20).mean().iloc[-1])
        ema50 = float(close.ewm(span=50).mean().iloc[-1])
        current = float(close.iloc[-1])

        delta = close.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / loss.replace(0, float("nan"))
        rsi = float((100 - 100 / (1 + rs)).iloc[-1])

        score = 50
        if rsi > 50:
            score += min((rsi - 50) * 0.5, 20)
        else:
            score -= min((50 - rsi) * 0.5, 20)
        if current > ema20 > ema50:
            score += 15
        elif current < ema20 < ema50:
            score -= 15
        score = max(0, min(100, score))

        return {
            "symbol": symbol,
            "price": round(current, 4),
            "rsi": round(rsi, 1),
            "momentum_score": round(score, 1),
            "signal": "bullish" if score >= 65 else ("bearish" if score <= 35 else "neutral"),
        }
    except Exception:
        return None


def main():
    results = []
    for symbol in UNIVERSE:
        snap = get_snapshot(symbol)
        if snap:
            results.append(snap)
        time.sleep(0.2)  # rate limit

    results.sort(key=lambda x: x["momentum_score"], reverse=True)
    print(json.dumps({"scanned": len(results), "instruments": results}))


if __name__ == "__main__":
    main()
```

**Step 3: Smoke test**

```bash
cd ~/.openclaw/workspace/skills/trading-instrument-scanner
ALPACA_API_KEY=your-key ALPACA_SECRET_KEY=your-secret \
  python3 scripts/scan_instruments.py
```

Expected: JSON list of instruments ranked by momentum_score.

---

## Task 6: portfolio-state skill

**Files:**
- Create: `~/.openclaw/workspace/skills/trading-portfolio-state/SKILL.md`
- Create: `~/.openclaw/workspace/skills/trading-portfolio-state/scripts/get_portfolio.py`

**Step 1: Create SKILL.md**

```markdown
---
name: trading-portfolio-state
description: Get current Alpaca account state — equity, cash, positions, P&L, today's trade count
metadata:
  openclaw:
    requires:
      bins: ["python3"]
      env: ["ALPACA_API_KEY", "ALPACA_SECRET_KEY"]
---

## Instructions

To check the current portfolio state, run:

```
python3 scripts/get_portfolio.py
```

Returns JSON with: equity, cash, buying_power, positions (with unrealized P&L),
today's closed trades P&L, and a trades_today count (read from today's memory file).
```

**Step 2: Create get_portfolio.py**

```python
#!/usr/bin/env python3
"""Fetch Alpaca account state and current positions."""
import json
import os
import sys
from datetime import date
from pathlib import Path

import requests

ALPACA_KEY = os.environ["ALPACA_API_KEY"]
ALPACA_SECRET = os.environ["ALPACA_SECRET_KEY"]
BASE_URL = "https://api.alpaca.markets/v2"
HEADERS = {
    "APCA-API-KEY-ID": ALPACA_KEY,
    "APCA-API-SECRET-KEY": ALPACA_SECRET,
}


def get_account() -> dict:
    resp = requests.get(f"{BASE_URL}/account", headers=HEADERS, timeout=10)
    resp.raise_for_status()
    a = resp.json()
    return {
        "equity": float(a["equity"]),
        "cash": float(a["cash"]),
        "buying_power": float(a["buying_power"]),
        "portfolio_value": float(a["portfolio_value"]),
        "daytrade_count": int(a.get("daytrade_count", 0)),
    }


def get_positions() -> list[dict]:
    resp = requests.get(f"{BASE_URL}/positions", headers=HEADERS, timeout=10)
    resp.raise_for_status()
    positions = []
    for p in resp.json():
        positions.append({
            "symbol": p["symbol"],
            "qty": float(p["qty"]),
            "market_value": float(p["market_value"]),
            "avg_entry": float(p["avg_entry_price"]),
            "current_price": float(p["current_price"]),
            "unrealized_pl": float(p["unrealized_pl"]),
            "unrealized_plpc": float(p["unrealized_plpc"]),
        })
    return positions


def count_trades_today() -> int:
    """Count trades logged in today's memory file."""
    today = date.today().isoformat()
    memory_file = Path.home() / f".openclaw/workspace/memory/{today}.md"
    if not memory_file.exists():
        return 0
    content = memory_file.read_text()
    return content.count("TRADE_EXECUTED")


def main():
    try:
        account = get_account()
        positions = get_positions()
        trades_today = count_trades_today()

        total_unrealized_pl = sum(p["unrealized_pl"] for p in positions)
        position_count = len(positions)

        print(json.dumps({
            "account": account,
            "positions": positions,
            "position_count": position_count,
            "total_unrealized_pl": round(total_unrealized_pl, 2),
            "trades_today": trades_today,
        }))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
```

**Step 3: Smoke test**

```bash
cd ~/.openclaw/workspace/skills/trading-portfolio-state
ALPACA_API_KEY=your-key ALPACA_SECRET_KEY=your-secret \
  python3 scripts/get_portfolio.py
```

Expected: JSON with account equity and empty positions array (if no open positions).

---

## Task 7: trade-execution skill

**Files:**
- Create: `~/.openclaw/workspace/skills/trading-execution/SKILL.md`
- Create: `~/.openclaw/workspace/skills/trading-execution/scripts/execute_trade.py`

**Step 1: Create SKILL.md**

```markdown
---
name: trading-execution
description: Execute a buy or sell order via Alpaca live trading with built-in safety checks
metadata:
  openclaw:
    requires:
      bins: ["python3"]
      env: ["ALPACA_API_KEY", "ALPACA_SECRET_KEY"]
---

## Instructions

To execute a trade, run one of:

```
python3 scripts/execute_trade.py --action buy --symbol GLD --notional 20.00
python3 scripts/execute_trade.py --action sell --symbol GLD
python3 scripts/execute_trade.py --action close_all
```

`--notional` is the dollar amount to buy (fractional shares supported).
`--action sell` closes the entire position in that symbol.

The script enforces safety checks:
- Will refuse if notional > 25% of current portfolio value
- Will refuse if the market is closed
- Returns trade confirmation with fill price and quantity

Always log the result to the trade journal after executing.
```

**Step 2: Create execute_trade.py**

```python
#!/usr/bin/env python3
"""Execute trades via Alpaca live trading API with safety checks."""
import argparse
import json
import os
import sys

import requests

ALPACA_KEY = os.environ["ALPACA_API_KEY"]
ALPACA_SECRET = os.environ["ALPACA_SECRET_KEY"]
BASE_URL = "https://api.alpaca.markets/v2"
HEADERS = {
    "APCA-API-KEY-ID": ALPACA_KEY,
    "APCA-API-SECRET-KEY": ALPACA_SECRET,
    "Content-Type": "application/json",
}
MAX_POSITION_PCT = 0.25


def get_portfolio_value() -> float:
    resp = requests.get(f"{BASE_URL}/account", headers=HEADERS, timeout=10)
    resp.raise_for_status()
    return float(resp.json()["portfolio_value"])


def is_market_open() -> bool:
    resp = requests.get(f"{BASE_URL}/clock", headers=HEADERS, timeout=10)
    resp.raise_for_status()
    return resp.json()["is_open"]


def buy(symbol: str, notional: float) -> dict:
    portfolio_value = get_portfolio_value()
    max_notional = portfolio_value * MAX_POSITION_PCT

    if notional > max_notional:
        return {
            "error": f"Position size ${notional:.2f} exceeds 25% limit (${max_notional:.2f})",
            "rejected": True,
        }

    if not is_market_open():
        return {"error": "Market is closed", "rejected": True}

    resp = requests.post(
        f"{BASE_URL}/orders",
        headers=HEADERS,
        json={
            "symbol": symbol,
            "notional": str(round(notional, 2)),
            "side": "buy",
            "type": "market",
            "time_in_force": "day",
        },
        timeout=10,
    )
    resp.raise_for_status()
    order = resp.json()
    return {
        "action": "buy",
        "symbol": symbol,
        "notional": notional,
        "order_id": order["id"],
        "status": order["status"],
        "filled_qty": order.get("filled_qty"),
        "filled_avg_price": order.get("filled_avg_price"),
    }


def sell(symbol: str) -> dict:
    if not is_market_open():
        return {"error": "Market is closed", "rejected": True}

    resp = requests.delete(
        f"{BASE_URL}/positions/{symbol}",
        headers=HEADERS,
        params={"percentage": "100"},
        timeout=10,
    )
    if resp.status_code == 404:
        return {"error": f"No position in {symbol}", "rejected": True}
    resp.raise_for_status()
    order = resp.json()
    return {
        "action": "sell",
        "symbol": symbol,
        "order_id": order["id"],
        "status": order["status"],
    }


def close_all() -> dict:
    resp = requests.delete(f"{BASE_URL}/positions", headers=HEADERS, timeout=10)
    resp.raise_for_status()
    return {"action": "close_all", "closed": resp.json()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", required=True, choices=["buy", "sell", "close_all"])
    parser.add_argument("--symbol")
    parser.add_argument("--notional", type=float)
    args = parser.parse_args()

    try:
        if args.action == "buy":
            if not args.symbol or not args.notional:
                print(json.dumps({"error": "--symbol and --notional required for buy"}))
                sys.exit(1)
            result = buy(args.symbol, args.notional)
        elif args.action == "sell":
            if not args.symbol:
                print(json.dumps({"error": "--symbol required for sell"}))
                sys.exit(1)
            result = sell(args.symbol)
        elif args.action == "close_all":
            result = close_all()

        print(json.dumps(result))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
```

**Step 3: Smoke test (READ ONLY — verifies connection, does not trade)**

```bash
cd ~/.openclaw/workspace/skills/trading-execution
ALPACA_API_KEY=your-key ALPACA_SECRET_KEY=your-secret \
  python3 -c "
import os; os.environ['ALPACA_API_KEY']='your-key'; os.environ['ALPACA_SECRET_KEY']='your-secret'
import requests
r = requests.get('https://api.alpaca.markets/v2/clock',
  headers={'APCA-API-KEY-ID': os.environ['ALPACA_API_KEY'],
           'APCA-API-SECRET-KEY': os.environ['ALPACA_SECRET_KEY']})
print(r.json())
"
```

Expected: `{"timestamp": "...", "is_open": true/false, "next_open": "...", "next_close": "..."}`

---

## Task 8: trade-journal skill

**Files:**
- Create: `~/.openclaw/workspace/skills/trading-journal/SKILL.md`
- Create: `~/.openclaw/workspace/skills/trading-journal/scripts/log_trade.py`
- Create: `~/.openclaw/workspace/skills/trading-journal/scripts/get_journal.py`

**Step 1: Create SKILL.md**

```markdown
---
name: trading-journal
description: Log completed trades to the persistent journal and retrieve trade history
metadata:
  openclaw:
    requires:
      bins: ["python3"]
      env: []
---

## Instructions

**To log a trade after execution:**

```
python3 scripts/log_trade.py \
  --symbol GLD \
  --action buy \
  --notional 20.00 \
  --price 185.50 \
  --reasoning "RSI bullish divergence + positive Fed news, momentum_score=72"
```

**To log a closed trade with outcome:**

```
python3 scripts/log_trade.py \
  --symbol GLD \
  --action sell \
  --notional 20.40 \
  --price 187.10 \
  --entry_price 185.50 \
  --reasoning "Take profit: +0.86% gain, momentum fading"
```

**To retrieve recent trade history:**

```
python3 scripts/get_journal.py --days 7
```

Always log trades immediately after execution. Use the journal to inform self-reflection.
```

**Step 2: Create log_trade.py**

```python
#!/usr/bin/env python3
"""Append a trade record to today's memory file."""
import argparse
import json
from datetime import date, datetime
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--action", required=True, choices=["buy", "sell"])
    parser.add_argument("--notional", type=float, required=True)
    parser.add_argument("--price", type=float, required=True)
    parser.add_argument("--entry_price", type=float, default=None)
    parser.add_argument("--reasoning", required=True)
    args = parser.parse_args()

    today = date.today().isoformat()
    memory_dir = Path.home() / ".openclaw/workspace/memory"
    memory_dir.mkdir(parents=True, exist_ok=True)
    journal_file = memory_dir / f"{today}.md"

    pnl = None
    pnl_pct = None
    if args.action == "sell" and args.entry_price:
        pnl = round(args.notional - (args.entry_price * (args.notional / args.price)), 2)
        pnl_pct = round((args.price - args.entry_price) / args.entry_price * 100, 2)

    record = {
        "timestamp": datetime.utcnow().isoformat(),
        "symbol": args.symbol,
        "action": args.action,
        "notional": args.notional,
        "price": args.price,
        "entry_price": args.entry_price,
        "pnl": pnl,
        "pnl_pct": pnl_pct,
        "reasoning": args.reasoning,
    }

    entry = f"\n## TRADE_EXECUTED {datetime.utcnow().strftime('%H:%M:%S UTC')}\n"
    entry += f"```json\n{json.dumps(record, indent=2)}\n```\n"

    with journal_file.open("a") as f:
        f.write(entry)

    print(json.dumps({"logged": True, "file": str(journal_file), "record": record}))


if __name__ == "__main__":
    main()
```

**Step 3: Create get_journal.py**

```python
#!/usr/bin/env python3
"""Retrieve trade history from memory files."""
import argparse
import json
import re
from datetime import date, timedelta
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()

    memory_dir = Path.home() / ".openclaw/workspace/memory"
    trades = []

    for i in range(args.days):
        day = (date.today() - timedelta(days=i)).isoformat()
        journal_file = memory_dir / f"{day}.md"
        if not journal_file.exists():
            continue
        content = journal_file.read_text()
        # Extract JSON blocks after TRADE_EXECUTED markers
        blocks = re.findall(r"TRADE_EXECUTED.*?```json\n(.*?)```", content, re.DOTALL)
        for block in blocks:
            try:
                trades.append(json.loads(block.strip()))
            except json.JSONDecodeError:
                pass

    trades.sort(key=lambda t: t.get("timestamp", ""), reverse=True)
    print(json.dumps({"trade_count": len(trades), "trades": trades}))


if __name__ == "__main__":
    main()
```

**Step 4: Smoke test**

```bash
cd ~/.openclaw/workspace/skills/trading-journal
python3 scripts/log_trade.py \
  --symbol TEST --action buy --notional 10.00 --price 100.00 \
  --reasoning "smoke test entry"
python3 scripts/get_journal.py --days 1
```

Expected: journal file created, trade retrieved in get_journal output.

---

## Task 9: self-reflection skill

**Files:**
- Create: `~/.openclaw/workspace/skills/trading-reflection/SKILL.md`
- Create: `~/.openclaw/workspace/skills/trading-reflection/scripts/prepare_reflection.py`

**Step 1: Create SKILL.md**

```markdown
---
name: trading-reflection
description: Prepare a structured reflection report from recent trade history for end-of-day strategy review
metadata:
  openclaw:
    requires:
      bins: ["python3"]
      env: []
---

## Instructions

At end of day (after 4 PM ET), run:

```
python3 scripts/prepare_reflection.py
```

This returns a structured summary of today's and this week's trades.
Use this data to:
1. Assess which signals led to winning vs losing trades
2. Identify any instruments or conditions to avoid
3. Update the strategy notes section of MEMORY.md with your conclusions
4. Write a brief summary of learnings to today's memory file

Be honest and specific in your reflection. Update MEMORY.md directly with revised strategy notes.
```

**Step 2: Create prepare_reflection.py**

```python
#!/usr/bin/env python3
"""Prepare reflection data: today's trades + 7-day summary stats."""
import json
import re
from datetime import date, timedelta
from pathlib import Path


def load_trades(days: int) -> list[dict]:
    memory_dir = Path.home() / ".openclaw/workspace/memory"
    trades = []
    for i in range(days):
        day = (date.today() - timedelta(days=i)).isoformat()
        f = memory_dir / f"{day}.md"
        if not f.exists():
            continue
        content = f.read_text()
        blocks = re.findall(r"TRADE_EXECUTED.*?```json\n(.*?)```", content, re.DOTALL)
        for block in blocks:
            try:
                t = json.loads(block.strip())
                t["_date"] = day
                trades.append(t)
            except Exception:
                pass
    return trades


def main():
    today_trades = load_trades(1)
    week_trades = load_trades(7)

    closed = [t for t in week_trades if t.get("pnl") is not None]
    wins = [t for t in closed if (t["pnl"] or 0) > 0]
    losses = [t for t in closed if (t["pnl"] or 0) <= 0]
    total_pnl = sum(t["pnl"] for t in closed)
    win_rate = len(wins) / len(closed) if closed else 0

    # Symbols with best/worst performance
    symbol_pnl: dict[str, float] = {}
    for t in closed:
        symbol_pnl[t["symbol"]] = symbol_pnl.get(t["symbol"], 0) + (t["pnl"] or 0)

    sorted_symbols = sorted(symbol_pnl.items(), key=lambda x: x[1], reverse=True)

    print(json.dumps({
        "today": {
            "trades": today_trades,
            "count": len(today_trades),
        },
        "week_summary": {
            "total_trades": len(week_trades),
            "closed_trades": len(closed),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(win_rate, 3),
            "total_pnl": round(total_pnl, 2),
            "best_symbols": sorted_symbols[:3],
            "worst_symbols": sorted_symbols[-3:] if len(sorted_symbols) >= 3 else [],
        },
        "all_closed_trades": closed,
    }))


if __name__ == "__main__":
    main()
```

---

## Task 10: End-of-day cron job

**Step 1: Add the end-of-day reflection cron**

Once OpenClaw is running, register the end-of-day job:

```bash
openclaw cron add \
  --name "End of day reflection" \
  --cron "5 16 * * 1-5" \
  --session isolated \
  --message "Market is now closed. Run the reflection skill: python3 scripts/prepare_reflection.py — then review the results, update MEMORY.md strategy notes with your honest assessment of what worked today, and post a daily summary to Slack." \
  --announce \
  --channel slack
```

**Step 2: Add a market-open morning briefing cron**

```bash
openclaw cron add \
  --name "Morning market briefing" \
  --cron "30 9 * * 1-5" \
  --session isolated \
  --message "Market opens in 0 minutes. Run instrument-scanner and news-sentiment. Review your strategy notes in MEMORY.md. Post a morning briefing to Slack: top 3 instruments to watch today and why." \
  --announce \
  --channel slack
```

---

## Task 11: Security hardening

**Step 1: Create unprivileged trader user**

```bash
sudo useradd -r -s /bin/bash -m trader
sudo mkdir -p /home/trader/.openclaw
sudo cp -r ~/.openclaw /home/trader/
sudo chown -R trader:trader /home/trader/.openclaw
sudo chmod 600 /home/trader/.openclaw/openclaw.json
```

**Step 2: Update systemd service to use trader user**

The service file already specifies `User=trader`. Enable and verify:

```bash
sudo systemctl daemon-reload
sudo systemctl start openclaw
sudo systemctl status openclaw
```

Expected: `active (running)`

**Step 3: Verify Tailscale is blocking external access**

```bash
# On VPS — confirm only Tailscale interface is listening on port 18789
ss -tlnp | grep 18789
```

Expected: bound to `100.x.x.x` (Tailscale IP) or `127.0.0.1`, NOT `0.0.0.0`

If bound to `0.0.0.0`, add to openclaw.json:
```json5
gateway: {
  host: "127.0.0.1",  // add this line
  port: 18789,
  ...
}
```

**Step 4: Verify Alpaca key has no withdrawal permissions**

Log into Alpaca dashboard → API Keys → confirm the key does NOT have:
- Bank transfers
- Account management
- Wire transfers

Only "Trading" scope should be enabled.

**Step 5: Set up log rotation**

```bash
sudo tee /etc/logrotate.d/openclaw << 'EOF'
/var/log/openclaw/*.log {
    daily
    rotate 14
    compress
    missingok
    notifempty
}
EOF
```

---

## Task 12: First run and validation

**Step 1: Start OpenClaw**

```bash
sudo systemctl start openclaw
journalctl -u openclaw -f
```

Expected: OpenClaw starts, connects to Slack, logs "Gateway ready".

**Step 2: Test Slack connection**

In your Slack workspace, DM the bot:
```
status
```

Expected: bot replies with account equity and position count.

**Step 3: Trigger a manual scan**

DM the bot:
```
Run instrument-scanner and tell me the top 3 commodity ETFs by momentum right now
```

Expected: bot runs the scan script and replies with ranked results.

**Step 4: Trigger a manual reflection**

DM the bot:
```
reflect
```

Expected: bot runs prepare_reflection.py and reports (no trades yet, so it will note that).

**Step 5: Watch the first autonomous heartbeat**

Wait for the next 90-minute heartbeat. Check Slack — the bot should post either a trade notification or a "no trades — [reason]" message.

Check journal:
```bash
python3 ~/.openclaw/workspace/skills/trading-journal/scripts/get_journal.py --days 1
```

---

## Task 13: Ongoing maintenance notes

- **Update MEMORY.md peak equity** manually after strong performance months, or let the agent track it via its own file writes
- **Monitor journalctl** for errors: `journalctl -u openclaw --since "1 hour ago"`
- **OpenClaw updates:** `openclaw update` — check release notes before updating on a live trading system
- **Add new instruments:** Edit the `UNIVERSE` list in `scan_instruments.py` and restart OpenClaw
- **Adjust heartbeat frequency:** Change `every` in `openclaw.json` and restart (`sudo systemctl restart openclaw`)
- **Emergency stop:** DM the bot `pause` or `sudo systemctl stop openclaw`
