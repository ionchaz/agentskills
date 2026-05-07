#!/usr/bin/env python3
"""Place a limit or market order on Polymarket via the CLOB API."""

import argparse
import json
import os
import sys

CLOB_API = "https://clob.polymarket.com"


def get_env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        print(f"Error: environment variable {name} is not set.", file=sys.stderr)
        sys.exit(1)
    return val


def fetch_order_book(condition_id: str, token_id: str | None) -> dict:
    import requests

    if token_id:
        resp = requests.get(f"{CLOB_API}/book", params={"token_id": token_id}, timeout=15)
    else:
        resp = requests.get(f"{CLOB_API}/markets/{condition_id}", timeout=15)
    resp.raise_for_status()
    return resp.json()


def resolve_token_id(condition_id: str, outcome: str) -> str:
    """Fetch market info and return the token ID for the given outcome."""
    import requests

    resp = requests.get(f"{CLOB_API}/markets/{condition_id}", timeout=15)
    resp.raise_for_status()
    market = resp.json()

    tokens = market.get("tokens", [])
    for token in tokens:
        if token.get("outcome", "").upper() == outcome.upper():
            return token["token_id"]

    # fallback: YES = index 0, NO = index 1
    if tokens:
        idx = 0 if outcome.upper() == "YES" else 1
        return tokens[min(idx, len(tokens) - 1)]["token_id"]

    raise ValueError(f"Could not find token ID for outcome '{outcome}' in market {condition_id}")


def place_order(
    condition_id: str,
    outcome: str,
    amount_usdc: float,
    price: float | None,
    dry_run: bool,
) -> dict:
    from py_clob_client.client import ClobClient
    from py_clob_client.clob_types import ApiCreds, OrderArgs, OrderType

    api_key = get_env("POLYMARKET_API_KEY")
    api_secret = get_env("POLYMARKET_API_SECRET")
    api_passphrase = get_env("POLYMARKET_API_PASSPHRASE")
    private_key = get_env("PRIVATE_KEY")

    creds = ApiCreds(
        api_key=api_key,
        api_secret=api_secret,
        api_passphrase=api_passphrase,
    )

    client = ClobClient(
        host=CLOB_API,
        key=private_key,
        chain_id=137,  # Polygon
        creds=creds,
    )

    token_id = resolve_token_id(condition_id, outcome)

    if price is None:
        # market order: use best available ask price + 1 tick
        import requests as req
        book = req.get(f"{CLOB_API}/book", params={"token_id": token_id}, timeout=15).json()
        asks = book.get("asks", [])
        if not asks:
            raise ValueError("Order book has no asks — cannot determine market price")
        price = float(asks[0]["price"]) + 0.01
        price = min(price, 0.99)
        print(f"Using market price: {price:.4f} (best ask + 1 tick)")

    size = round(amount_usdc / price, 4)

    order_args = OrderArgs(
        token_id=token_id,
        price=price,
        size=size,
        side="BUY",
    )

    summary = {
        "condition_id": condition_id,
        "outcome": outcome,
        "token_id": token_id,
        "price": price,
        "size_tokens": size,
        "cost_usdc": round(price * size, 4),
        "dry_run": dry_run,
    }

    if dry_run:
        print("\n[DRY RUN] Order NOT submitted. Would place:")
        print(json.dumps(summary, indent=2))
        return summary

    resp = client.create_and_post_order(order_args, OrderType.GTC)
    summary["order_id"] = resp.get("orderID") or resp.get("id")
    summary["status"] = resp.get("status")
    print("\nOrder placed:")
    print(json.dumps(summary, indent=2))
    return summary


def main():
    parser = argparse.ArgumentParser(description="Place a Polymarket trade")
    parser.add_argument("--condition-id", required=True, help="Market condition ID (0x...)")
    parser.add_argument(
        "--outcome", required=True, choices=["YES", "NO"], help="Outcome to buy"
    )
    parser.add_argument("--amount", type=float, required=True, help="USDC amount to spend")
    parser.add_argument(
        "--price", type=float, default=None,
        help="Limit price (0–1). Omit for market order."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print the order without submitting it"
    )
    args = parser.parse_args()

    if args.amount <= 0:
        print("Error: --amount must be positive", file=sys.stderr)
        sys.exit(1)
    if args.price is not None and not (0 < args.price < 1):
        print("Error: --price must be between 0 and 1 (exclusive)", file=sys.stderr)
        sys.exit(1)

    print(f"{'[DRY RUN] ' if args.dry_run else ''}Placing order:")
    print(f"  Market:  {args.condition_id}")
    print(f"  Outcome: {args.outcome}")
    print(f"  Amount:  ${args.amount:.2f} USDC")
    print(f"  Price:   {args.price if args.price else 'market'}")

    try:
        result = place_order(
            condition_id=args.condition_id,
            outcome=args.outcome,
            amount_usdc=args.amount,
            price=args.price,
            dry_run=args.dry_run,
        )
    except Exception as e:
        print(f"\nError placing order: {e}", file=sys.stderr)
        sys.exit(1)

    if not args.dry_run and result.get("order_id"):
        print(f"\nOrder ID: {result['order_id']}")
        print("Track your position at https://polymarket.com/portfolio")


if __name__ == "__main__":
    main()
