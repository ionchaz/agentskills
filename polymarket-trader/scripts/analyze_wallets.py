#!/usr/bin/env python3
"""Identify top-performing Polymarket wallets by win rate and profit."""

import argparse
import json
import sys
import time

import requests

DATA_API = "https://data-api.polymarket.com"
GAMMA_API = "https://gamma-api.polymarket.com"


def fetch_resolved_trades(limit: int = 500) -> list[dict]:
    """Fetch recently resolved market positions from the data API."""
    resp = requests.get(
        f"{DATA_API}/positions",
        params={"limit": limit, "sortBy": "PROFIT", "sortDirection": "DESC"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_wallet_positions(address: str) -> list[dict]:
    resp = requests.get(
        f"{DATA_API}/positions",
        params={"user": address, "limit": 200},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def score_wallet(positions: list[dict], min_trades: int = 10) -> dict | None:
    """Return performance stats for a wallet, or None if below min_trades."""
    resolved = [p for p in positions if p.get("curPrice") in (0.0, 1.0) or p.get("redeemed")]
    if len(resolved) < min_trades:
        return None

    wins = sum(1 for p in resolved if float(p.get("curPrice", 0)) >= 0.99 or p.get("redeemed"))
    total_profit = sum(float(p.get("cashPnl", 0)) for p in resolved)
    avg_entry = sum(float(p.get("avgPrice", 0.5)) for p in resolved) / len(resolved)

    return {
        "trades": len(resolved),
        "wins": wins,
        "win_rate": wins / len(resolved),
        "total_profit_usdc": round(total_profit, 2),
        "avg_entry_price": round(avg_entry, 4),
    }


def get_top_wallets(limit: int = 100, min_trades: int = 20) -> list[dict]:
    print("Fetching top positions from data API...")
    try:
        positions = fetch_resolved_trades(limit=500)
    except requests.RequestException as e:
        print(f"Error fetching positions: {e}", file=sys.stderr)
        sys.exit(1)

    # Collect unique wallet addresses from top positions
    seen: set[str] = set()
    addresses = []
    for p in positions:
        addr = p.get("proxyWallet") or p.get("user")
        if addr and addr not in seen:
            seen.add(addr)
            addresses.append(addr)
        if len(addresses) >= limit:
            break

    print(f"Scoring {len(addresses)} wallets (min {min_trades} resolved trades each)...")
    results = []
    for i, addr in enumerate(addresses):
        if i > 0 and i % 10 == 0:
            print(f"  {i}/{len(addresses)} wallets scored...")
            time.sleep(0.5)  # be polite to the API

        try:
            wallet_positions = fetch_wallet_positions(addr)
            stats = score_wallet(wallet_positions, min_trades)
            if stats:
                results.append({"address": addr, **stats})
        except requests.RequestException:
            continue

    results.sort(key=lambda w: (w["win_rate"], w["total_profit_usdc"]), reverse=True)
    return results


def main():
    parser = argparse.ArgumentParser(description="Rank Polymarket wallets by win rate and profit")
    parser.add_argument("--limit", type=int, default=100, help="Max wallets to evaluate")
    parser.add_argument("--min-trades", type=int, default=20, help="Min resolved trades required")
    parser.add_argument("--output", default="top_wallets.json", help="Output file path")
    args = parser.parse_args()

    wallets = get_top_wallets(args.limit, args.min_trades)

    with open(args.output, "w") as f:
        json.dump(wallets, f, indent=2)

    print(f"\nSaved {len(wallets)} qualifying wallets to {args.output}")
    print(f"\nTop 10 wallets:")
    for w in wallets[:10]:
        print(
            f"  {w['address'][:10]}... "
            f"win_rate={w['win_rate']:.1%}  "
            f"trades={w['trades']}  "
            f"profit=${w['total_profit_usdc']:,.2f}"
        )


if __name__ == "__main__":
    main()
