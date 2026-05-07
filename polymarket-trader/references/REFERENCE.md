# Polymarket Trader — Technical Reference

## APIs

### Gamma API (market data, read-only)
Base: `https://gamma-api.polymarket.com`

| Endpoint | Description |
|---|---|
| `GET /markets` | List markets. Params: `active`, `closed`, `limit`, `offset`, `order`, `ascending` |
| `GET /markets/{slug}` | Single market by slug |
| `GET /events` | List events (groups of related markets) |

Key `order` values: `volume24hr`, `startDate`, `endDate`, `liquidity`

### Data API (positions & history, read-only)
Base: `https://data-api.polymarket.com`

| Endpoint | Description |
|---|---|
| `GET /positions` | Open/closed positions. Params: `user`, `market`, `limit`, `sortBy`, `sortDirection` |
| `GET /activity` | Trade history. Params: `user`, `market`, `limit` |
| `GET /portfolio` | Aggregate P&L for a wallet |

`sortBy` options for `/positions`: `PROFIT`, `VOLUME`, `SIZE`

### CLOB API (order book & trading)
Base: `https://clob.polymarket.com`

| Endpoint | Auth | Description |
|---|---|---|
| `GET /markets/{condition_id}` | None | Market info including token IDs |
| `GET /book` | None | Order book for a token. Param: `token_id` |
| `GET /last-trade-price` | None | Most recent trade price |
| `GET /spread` | None | Best bid/ask spread |
| `POST /order` | L2 API key | Create a limit order |
| `DELETE /order/{order_id}` | L2 API key | Cancel an order |
| `GET /orders` | L2 API key | List open orders for your wallet |

## Authentication

Trading requires L2 API credentials derived from your wallet private key. Generate them at `https://polymarket.com/settings`.

```python
from py_clob_client.client import ClobClient
from py_clob_client.clob_types import ApiCreds

creds = ApiCreds(
    api_key=os.environ["POLYMARKET_API_KEY"],
    api_secret=os.environ["POLYMARKET_API_SECRET"],
    api_passphrase=os.environ["POLYMARKET_API_PASSPHRASE"],
)
client = ClobClient(
    host="https://clob.polymarket.com",
    key=os.environ["PRIVATE_KEY"],
    chain_id=137,  # Polygon mainnet
    creds=creds,
)
```

## Token IDs vs Condition IDs

Every market (`condition_id`, a 0x hex string) contains two ERC-1155 tokens:
- **YES token** — redeems for $1 if the outcome resolves YES
- **NO token** — redeems for $1 if the outcome resolves NO

The CLOB operates on token IDs, not condition IDs. Always call `GET /markets/{condition_id}` first to get the token IDs for each outcome.

## Order Types

| Type | Description |
|---|---|
| `GTC` | Good-till-cancelled limit order. Most common. |
| `FOK` | Fill-or-kill. Executes fully immediately or cancels. |
| `GTD` | Good-till-date. Specify expiration timestamp. |

## Fee Structure

- **Taker fee**: 2% of trade value (market orders)
- **Maker fee**: 0% (limit orders that add liquidity)
- Use limit orders when possible to avoid taker fees.
- Factor fees into edge calculations: a 2% fee means you need at least a 2% edge just to break even.

## Price Mechanics

- Prices are expressed in USDC per token (0.00 – 1.00)
- A YES price of `0.65` means the market prices a 65% chance of YES
- At resolution: YES tokens pay $1 if YES wins, $0 if NO wins
- Minimum tick size: 0.01

## Wallet Analysis Methodology

### Win Rate Calculation
```
win_rate = resolved_winning_positions / total_resolved_positions
```
Only count positions where the outcome is fully resolved (price = 0 or 1).

### Edge Score
```
edge = whale_yes_consensus - current_yes_price
```
- Positive edge → whales lean YES, market underprices YES → BUY YES
- Negative edge → whales lean NO, market overprices YES → BUY NO

### Whale Consensus
```
whale_yes_consensus = yes_whale_count / (yes_whale_count + no_whale_count)
```
Weighted by number of wallets (not position size) to reduce Sybil influence.

## Risk Management Rules

1. **Max 5% of bankroll per trade.** With $200, that's $10/trade.
2. **Max 10 open positions at once.** Diversify across uncorrelated markets.
3. **Require ≥ 5 distinct whale wallets** on your side before trading.
4. **Avoid markets resolving in < 3 days** unless edge is ≥ 0.15.
5. **Never chase.** If you miss an entry, wait for the next opportunity.
6. **Set a daily loss limit.** Stop trading for the day if down 20%.

## Polymarket CLOB Python Client

Install: `pip install py-clob-client`

GitHub: `https://github.com/Polymarket/py-clob-client`

### Placing a GTC Limit Order

```python
from py_clob_client.clob_types import OrderArgs, OrderType

order = client.create_and_post_order(
    OrderArgs(
        token_id="0xTOKEN_ID",
        price=0.45,     # limit price
        size=22.22,     # number of tokens (amount / price)
        side="BUY",
    ),
    OrderType.GTC,
)
print(order["orderID"])
```

### Checking Your Balance

```python
balance = client.get_balance()
print(f"USDC balance: {balance}")
```

### Cancelling an Order

```python
client.cancel(order_id="ORDER_ID")
```

## Common Errors

| Error | Cause | Fix |
|---|---|---|
| `401 Unauthorized` | Wrong or expired API credentials | Regenerate L2 keys at polymarket.com/settings |
| `400 insufficient funds` | Not enough USDC in your wallet | Deposit USDC on Polygon |
| `400 min order size` | Order too small | Minimum order is ~$1 |
| `429 Too Many Requests` | Rate limit exceeded | Add `time.sleep(0.5)` between requests |
| `Could not find token ID` | Wrong condition_id | Verify with `GET /markets/{condition_id}` |

## Useful Resources

- Polymarket CLOB docs: `https://docs.polymarket.com/#clob`
- py-clob-client examples: `https://github.com/Polymarket/py-clob-client/tree/master/examples`
- Polymarket data dashboard: `https://polymarket.com/leaderboard`
- On-chain resolution: markets resolve via UMA's Optimistic Oracle on Polygon
