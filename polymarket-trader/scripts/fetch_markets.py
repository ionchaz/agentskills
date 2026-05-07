#!/usr/bin/env python3
"""Fetch active Polymarket markets sorted by volume."""

import argparse
import json
import sys
from datetime import datetime, timezone

import requests

GAMMA_API = "https://gamma-api.polymarket.com"


def fetch_markets(limit: int = 50, min_volume: float = 10_000) -> list[dict]:
    markets = []
    offset = 0
    page_size = 100

    while len(markets) < limit * 3:  # fetch extra so we can filter
        resp = requests.get(
            f"{GAMMA_API}/markets",
            params={
                "active": "true",
                "closed": "false",
                "limit": page_size,
                "offset": offset,
                "order": "volume24hr",
                "ascending": "false",
            },
            timeout=30,
        )
        resp.raise_for_status()
        page = resp.json()
        if not page:
            break
        markets.extend(page)
        offset += page_size
        if len(page) < page_size:
            break

    now = datetime.now(timezone.utc)
    results = []
    for m in markets:
        vol = float(m.get("volume24hr") or 0)
        if vol < min_volume:
            continue
        end_date = m.get("endDate") or m.get("end_date_iso")
        if end_date:
            try:
                end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
                if end_dt <= now:
                    continue
                days_left = (end_dt - now).days
            except ValueError:
                days_left = None
        else:
            days_left = None

        outcomes = m.get("outcomes", "[]")
        if isinstance(outcomes, str):
            try:
                outcomes = json.loads(outcomes)
            except json.JSONDecodeError:
                outcomes = []

        prices = m.get("outcomePrices", "[]")
        if isinstance(prices, str):
            try:
                prices = json.loads(prices)
            except json.JSONDecodeError:
                prices = []

        results.append(
            {
                "condition_id": m.get("conditionId"),
                "question": m.get("question"),
                "volume_24h": vol,
                "liquidity": float(m.get("liquidity") or 0),
                "outcomes": outcomes,
                "prices": [float(p) for p in prices],
                "days_left": days_left,
                "slug": m.get("slug"),
            }
        )

        if len(results) >= limit:
            break

    return results


def main():
    parser = argparse.ArgumentParser(description="Fetch active Polymarket markets")
    parser.add_argument("--limit", type=int, default=50, help="Max markets to return")
    parser.add_argument("--min-volume", type=float, default=10_000, help="Min 24h volume in USDC")
    parser.add_argument("--output", default="markets.json", help="Output file path")
    args = parser.parse_args()

    print(f"Fetching top {args.limit} markets with 24h volume ≥ ${args.min_volume:,.0f}...")
    try:
        markets = fetch_markets(args.limit, args.min_volume)
    except requests.RequestException as e:
        print(f"Error fetching markets: {e}", file=sys.stderr)
        sys.exit(1)

    with open(args.output, "w") as f:
        json.dump(markets, f, indent=2)

    print(f"Saved {len(markets)} markets to {args.output}")
    for m in markets[:10]:
        prices_str = " / ".join(
            f"{o}={p:.2f}" for o, p in zip(m["outcomes"], m["prices"])
        ) if m["outcomes"] and m["prices"] else "n/a"
        print(f"  [{m['volume_24h']:>10,.0f} USDC/24h] {m['question'][:60]:<60} {prices_str}")


if __name__ == "__main__":
    main()
