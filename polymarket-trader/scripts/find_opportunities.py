#!/usr/bin/env python3
"""Cross-reference whale wallets with active markets to find mispriced outcomes."""

import argparse
import json
import sys
import time

import requests

DATA_API = "https://data-api.polymarket.com"
MIN_EDGE = 0.05       # require at least 5pp gap between whale consensus and current price
MIN_WHALES = 3        # require at least this many whales on one side


def load_json(path: str) -> list:
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"Error loading {path}: {e}", file=sys.stderr)
        sys.exit(1)


def fetch_wallet_open_positions(address: str) -> list[dict]:
    resp = requests.get(
        f"{DATA_API}/positions",
        params={"user": address, "limit": 200, "sizeThreshold": "0.01"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def build_whale_positions(wallets: list[dict], market_condition_ids: set[str]) -> dict[str, dict]:
    """
    Returns a map of condition_id -> {"yes_whales": int, "no_whales": int, "yes_usdc": float, "no_usdc": float}
    """
    consensus: dict[str, dict] = {}

    print(f"Scanning open positions for {len(wallets)} whale wallets...")
    for i, wallet in enumerate(wallets):
        if i > 0 and i % 20 == 0:
            print(f"  {i}/{len(wallets)} wallets scanned...")
            time.sleep(0.3)

        try:
            positions = fetch_wallet_open_positions(wallet["address"])
        except requests.RequestException:
            continue

        for pos in positions:
            cid = pos.get("conditionId") or pos.get("market")
            if not cid or cid not in market_condition_ids:
                continue

            outcome = (pos.get("outcome") or "").upper()
            size = float(pos.get("size") or pos.get("currentValue") or 0)

            if cid not in consensus:
                consensus[cid] = {"yes_whales": 0, "no_whales": 0, "yes_usdc": 0.0, "no_usdc": 0.0}

            if outcome == "YES":
                consensus[cid]["yes_whales"] += 1
                consensus[cid]["yes_usdc"] += size
            elif outcome == "NO":
                consensus[cid]["no_whales"] += 1
                consensus[cid]["no_usdc"] += size

    return consensus


def score_opportunities(markets: list[dict], consensus: dict[str, dict]) -> list[dict]:
    opps = []
    for m in markets:
        cid = m.get("condition_id")
        if not cid or cid not in consensus:
            continue

        c = consensus[cid]
        total_whales = c["yes_whales"] + c["no_whales"]
        if total_whales < MIN_WHALES:
            continue

        yes_whale_frac = c["yes_whales"] / total_whales  # whale consensus probability for YES
        outcomes = m.get("outcomes", [])
        prices = m.get("prices", [])

        # find current YES price
        current_yes_price = None
        if outcomes and prices and len(outcomes) == len(prices):
            for outcome, price in zip(outcomes, prices):
                if str(outcome).upper() == "YES":
                    current_yes_price = price
                    break
        if current_yes_price is None and prices:
            current_yes_price = prices[0]  # assume first outcome is YES
        if current_yes_price is None:
            continue

        edge = yes_whale_frac - current_yes_price
        abs_edge = abs(edge)
        if abs_edge < MIN_EDGE:
            continue

        opps.append(
            {
                "condition_id": cid,
                "question": m.get("question"),
                "current_yes_price": round(current_yes_price, 4),
                "whale_yes_consensus": round(yes_whale_frac, 4),
                "edge": round(edge, 4),
                "abs_edge": round(abs_edge, 4),
                "whale_count": total_whales,
                "yes_whales": c["yes_whales"],
                "no_whales": c["no_whales"],
                "yes_usdc": round(c["yes_usdc"], 2),
                "no_usdc": round(c["no_usdc"], 2),
                "volume_24h": m.get("volume_24h"),
                "liquidity": m.get("liquidity"),
                "days_left": m.get("days_left"),
                "recommendation": "BUY YES" if edge > 0 else "BUY NO",
            }
        )

    opps.sort(key=lambda o: o["abs_edge"], reverse=True)
    return opps


def main():
    parser = argparse.ArgumentParser(description="Find mispriced Polymarket opportunities")
    parser.add_argument("--markets", default="markets.json", help="Path to markets.json")
    parser.add_argument("--wallets", default="top_wallets.json", help="Path to top_wallets.json")
    parser.add_argument("--min-edge", type=float, default=MIN_EDGE, help="Minimum edge score (0–1)")
    parser.add_argument("--min-whales", type=int, default=MIN_WHALES, help="Min whale count")
    parser.add_argument("--output", default="opportunities.json", help="Output file path")
    args = parser.parse_args()

    global MIN_EDGE, MIN_WHALES
    MIN_EDGE = args.min_edge
    MIN_WHALES = args.min_whales

    markets = load_json(args.markets)
    wallets = load_json(args.wallets)

    market_ids = {m["condition_id"] for m in markets if m.get("condition_id")}
    print(f"Loaded {len(markets)} markets, {len(wallets)} wallets")

    consensus = build_whale_positions(wallets, market_ids)
    print(f"Found whale activity in {len(consensus)} of the target markets")

    opps = score_opportunities(markets, consensus)

    with open(args.output, "w") as f:
        json.dump(opps, f, indent=2)

    print(f"\nFound {len(opps)} opportunities (edge ≥ {MIN_EDGE:.0%}, whales ≥ {MIN_WHALES})")
    print(f"Saved to {args.output}\n")

    if opps:
        print("Top opportunities:")
        for o in opps[:10]:
            print(
                f"  [{o['recommendation']:<8}] edge={o['edge']:+.2f}  "
                f"price={o['current_yes_price']:.2f}  whales={o['whale_count']}  "
                f"{o['question'][:55]}"
            )
    else:
        print("No opportunities found. Try reducing --min-edge or fetching more markets/wallets.")


if __name__ == "__main__":
    main()
