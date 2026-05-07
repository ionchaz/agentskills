---
name: polymarket-trader
description: Analyzes Polymarket prediction markets to find mispriced opportunities and execute trades. Use when the user wants to trade on Polymarket, find profitable prediction market opportunities, track whale wallets, or build a Polymarket trading strategy.
license: Apache-2.0
compatibility: Requires Python 3.9+, internet access, and a funded Polymarket account (USDC on Polygon). Set POLYMARKET_API_KEY, POLYMARKET_API_SECRET, POLYMARKET_API_PASSPHRASE, and WALLET_ADDRESS env vars before trading.
metadata:
  author: agentskills
  version: "1.0"
allowed-tools: Bash Read Write
---

# Polymarket Trader

A skill for analyzing Polymarket prediction markets, identifying mispriced outcomes, and executing trades — using the same data-driven approach that turned $200 into $14,300.

## Strategy Overview

1. **Scan active markets** — fetch markets ranked by volume and recent price movement
2. **Profile winning wallets** — identify wallets with high win rates on resolved markets
3. **Find mispricings** — look for markets where smart money and current price diverge
4. **Execute targeted trades** — place at most 10 high-conviction trades; never over-extend

## Quick Start — GUI Dashboard

Launch the interactive dashboard (recommended for most users):

```bash
pip install -r requirements.txt
streamlit run dashboard.py
```

Opens at `http://localhost:8501` with four tabs:
- **Markets** — live market browser with price bars and keyword search
- **Whale Wallets** — ranked leaderboard of high-win-rate wallets
- **Opportunities** — mispriced markets with edge scores and BUY recommendations
- **Trade** — order form with dry-run preview before committing real money

## Prerequisites (CLI scripts)

```bash
pip install -r requirements.txt
```

Environment variables required for trading (read-only analysis needs none):

| Variable | Description |
|---|---|
| `POLYMARKET_API_KEY` | L2 API key from Polymarket |
| `POLYMARKET_API_SECRET` | L2 API secret |
| `POLYMARKET_API_PASSPHRASE` | L2 API passphrase |
| `WALLET_ADDRESS` | Your Polygon wallet address |
| `PRIVATE_KEY` | Wallet private key (for signing orders) |

## Workflow

### Step 1 — Fetch active markets

```bash
python scripts/fetch_markets.py --limit 50 --min-volume 10000
```

Outputs `markets.json` with active markets sorted by volume. Review the list and pick target markets before proceeding.

### Step 2 — Analyze whale wallets

```bash
python scripts/analyze_wallets.py --limit 100 --min-trades 20
```

Outputs `top_wallets.json` with wallets ranked by win rate and total profit. Use this to identify which side of a market smart money favors.

### Step 3 — Find opportunities

```bash
python scripts/find_opportunities.py --markets markets.json --wallets top_wallets.json
```

Cross-references whale positions with current market prices. Outputs `opportunities.json` ranked by edge score (whale consensus vs. current price spread).

### Step 4 — Review and trade

Review `opportunities.json` carefully. For each opportunity:
- Check the market question, end date, and liquidity
- Confirm whale consensus is based on at least 5 distinct wallets
- Verify the edge score is ≥ 0.05 (5 percentage points of mispricing)

Then place a trade:

```bash
python scripts/place_trade.py \
  --condition-id <CONDITION_ID> \
  --outcome YES \
  --amount 20 \
  --dry-run
```

Remove `--dry-run` to execute for real. Start with small amounts ($10–$20 per trade).

## Risk Management

- **Never risk more than 5% of your bankroll on a single trade.**
- **Cap total open positions at 10 trades.**
- Polymarket charges a ~2% maker/taker fee — factor this into your edge calculation.
- Markets can remain mispriced for days; don't over-lever waiting for resolution.
- 92% of Polymarket wallets lose money. The edge from whale tracking is real but not guaranteed.

## Reading Opportunities Output

```json
{
  "condition_id": "0xabc...",
  "question": "Will X happen by Dec 31?",
  "current_yes_price": 0.42,
  "whale_yes_consensus": 0.61,
  "edge": 0.19,
  "whale_count": 12,
  "volume_24h": 85000,
  "recommendation": "BUY YES"
}
```

`edge` is the gap between whale consensus probability and current market price. Higher is better; anything below 0.05 is noise.

## Full Reference

See [references/REFERENCE.md](references/REFERENCE.md) for:
- Complete Polymarket API documentation
- CLOB order types and fee structure
- Wallet analysis methodology
- Troubleshooting common errors
