# Autonomous Trading Agent — OpenClaw Rebuild
**Date:** 2026-02-27
**Status:** Approved

---

## Goal

Replace the existing custom Python trading bot with a fully autonomous OpenClaw-based portfolio manager. The agent trades live US-listed instruments via Alpaca, learns from its own trade history, and requires zero human intervention for day-to-day operation. Max 5 trades per day. Controlled via Slack.

---

## Runtime Environment

- **Host:** Ubuntu VPS
- **Network:** Tailscale only — no open ports to the internet
- **Process manager:** systemd service (`openclaw.service`)
- **LLM:** MiniMax M2.5 via OpenRouter API
- **Broker:** Alpaca live trading (not paper), fractional shares enabled
- **Secrets:** All API keys in `.env`, loaded at runtime, never logged or committed

---

## Architecture

```
OpenClaw Daemon (systemd)
│
├── Memory Layer (OpenClaw native persistent memory)
│   ├── trade_journal        — every trade: symbol, side, size, entry, exit, P&L, reasoning
│   ├── strategy_notes       — agent's own evolving notes on what's working / not
│   └── market_observations  — patterns noticed over time, instrument notes
│
├── Skills (Python)
│   ├── market_data          — OHLCV, technicals via Alpaca Data API + Alpha Vantage
│   ├── news_sentiment       — NewsAPI headlines, scored by MiniMax M2.5
│   ├── instrument_scanner   — scans ETF universe + ADRs for opportunity signals
│   ├── trade_execution      — Alpaca live order placement (buy/sell/close)
│   ├── portfolio_state      — current positions, unrealized P&L, buying power, equity
│   └── self_reflection      — end-of-day: reviews journal, rewrites strategy_notes
│
└── Slack Bot
    ├── Outbound: trade notifications, daily summary, halt alerts
    └── Inbound commands: status, pause, resume, portfolio
```

---

## Agent Loop

**Frequency:** Every 90 minutes during US market hours (9:30 AM – 4:00 PM ET)

**Each cycle:**
1. Load persistent memory context (strategy_notes, recent journal entries, market_observations)
2. Fetch portfolio state from Alpaca (equity, positions, buying power)
3. Run instrument_scanner — evaluate current ETF universe + any flagged instruments
4. Fetch news via NewsAPI, score sentiment with MiniMax M2.5
5. MiniMax M2.5 receives full context package and reasons freely:
   - What opportunities exist right now?
   - What does my trade history tell me about similar setups?
   - What is my current risk exposure?
   - Should I trade? If so, what, how much, why?
6. Agent produces 0–5 trade proposals with explicit reasoning per trade
7. Execute approved trades via Alpaca
8. Post each trade to Slack with symbol, direction, size, and one-line reasoning
9. Log full trade record to trade_journal memory

**End-of-day reflection (4:05 PM ET, every trading day):**
1. Pull all trades from today's journal
2. Pull current P&L on closed positions
3. MiniMax M2.5 reviews: what worked, what didn't, what signals were misleading
4. Rewrites strategy_notes with updated beliefs
5. Posts daily summary to Slack: trades made, P&L, key learnings

---

## Instrument Universe

Dynamic — the agent decides what to trade based on where it believes it can find edge. Starting universe includes but is not limited to:

- **US Commodity ETFs:** GLD, SLV, USO, UNG, DBA, PDBC, CORN, WEAT, SOYB
- **International commodity exposure:** EWJ (Japan), RSX-equivalent, EM commodity ADRs
- **Broad ETFs:** when no commodity edge is apparent, agent may hold cash or broad index ETFs

**Instrument expansion by portfolio size:**
- **$100–$1,000:** Fractional ETF positions only
- **$1,000–$10,000:** ETFs + individual commodity stocks (miners, energy)
- **$10,000+:** Agent may reason about options/derivatives — human approval recommended at this stage

---

## Memory & Self-Learning

OpenClaw's native persistent memory provides cross-session continuity. Three memory namespaces:

**trade_journal** — append-only log per trade:
```
symbol, side, entry_price, exit_price, size, pnl, pnl_pct,
entry_reasoning, exit_reasoning, outcome_notes, timestamp
```

**strategy_notes** — free-form, rewritten nightly by the agent:
```
What signal combinations have predicted winning trades
What market conditions to avoid
Current instrument preferences and why
Risk sizing observations
```

**market_observations** — persistent notes on specific instruments:
```
Per-symbol notes: behavior patterns, correlations noticed, news sensitivity
```

---

## Safety Rails

| Rule | Behavior |
|------|----------|
| Equity drops 15% from all-time peak | Agent halts all trading, posts Slack alert, waits for `resume` command |
| Single-day loss exceeds 5% | Trading paused until next market open |
| Max 5 trades per day | Hard cap enforced in skill layer, not just LLM prompt |
| No trade > 25% of portfolio in one position | Enforced in trade_execution skill |
| Alpaca API key permissions | Trading only — no ACH, no wire, no account management |
| OpenClaw accessible only via Tailscale | No public internet exposure |

---

## Slack Interface

**Agent → Slack (automatic):**
- Trade executed: `BUY GLD $23.50 | reason: gold momentum + positive Fed news`
- Trade closed: `SELL GLD $24.10 | P&L: +$2.80 (+2.6%)`
- Daily summary: equity, trades today, P&L, one-paragraph reflection
- Halt alert: `⚠️ HALTED: drawdown limit hit. Equity: $84.50 (-15.5% from peak)`

**Slack → Agent (commands):**
- `status` — current equity, positions, trades today
- `portfolio` — full position breakdown
- `pause` — halt trading until resumed
- `resume` — re-enable trading
- `reflect` — trigger immediate self-reflection cycle

---

## Security Hardening

- `.env` file: `chmod 600`, never committed to git
- systemd service runs as unprivileged user (`trader`), not root
- Tailscale ACLs: only your devices can reach the VPS
- OpenClaw process has no sudo access
- Alpaca key: trading permissions only, verified before deploy
- Log files: sanitized — API keys and account numbers never appear in logs
- Automatic restarts: systemd `Restart=on-failure` with backoff

---

## Dependencies

```
openclaw (latest)
alpaca-py>=0.21.0
openai>=1.0.0          # OpenRouter uses OpenAI-compatible API
requests>=2.31.0
python-dotenv>=1.0.0
pandas>=2.0.0
ta>=0.11.0             # technical indicators
```

---

## Out of Scope

- Backtesting (existing backtester.py can be kept as a separate utility)
- Web dashboard
- Mobile app
- Multi-broker support
- Crypto trading (Alpaca supports it but adds complexity — revisit later)
