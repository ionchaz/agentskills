#!/usr/bin/env python3
"""Polymarket Trader Dashboard — Streamlit GUI for market analysis and trading."""

import json
import os
import time
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st

GAMMA_API = "https://gamma-api.polymarket.com"
DATA_API = "https://data-api.polymarket.com"
CLOB_API = "https://clob.polymarket.com"

st.set_page_config(
    page_title="Polymarket Trader",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .metric-card {
        background: #1e2130;
        border-radius: 8px;
        padding: 16px 20px;
        border: 1px solid #2d3147;
    }
    .edge-positive { color: #00c48c; font-weight: 700; }
    .edge-negative { color: #ff4b6e; font-weight: 700; }
    .badge-yes { background:#00c48c22; color:#00c48c; padding:2px 8px; border-radius:4px; font-size:12px; font-weight:700; }
    .badge-no  { background:#ff4b6e22; color:#ff4b6e; padding:2px 8px; border-radius:4px; font-size:12px; font-weight:700; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📈 Polymarket Trader")
st.caption("Data-driven prediction market analysis • whale tracking • opportunity detection")

tab_markets, tab_wallets, tab_opps, tab_trade = st.tabs(
    ["🏦 Markets", "🐋 Whale Wallets", "🎯 Opportunities", "⚡ Trade"]
)


# ── helpers ──────────────────────────────────────────────────────────────────

def get(url: str, params: dict | None = None) -> list | dict:
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def parse_json_field(val) -> list:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            return json.loads(val)
        except (json.JSONDecodeError, TypeError):
            return []
    return []


def price_bar(yes: float) -> str:
    yes_pct = int(yes * 100)
    no_pct = 100 - yes_pct
    return f"🟢 {yes_pct}%  🔴 {no_pct}%"


# ── Markets tab ───────────────────────────────────────────────────────────────

with tab_markets:
    col_l, col_r = st.columns([3, 1])
    with col_l:
        st.subheader("Active Markets")
    with col_r:
        min_vol = st.number_input("Min 24h volume ($)", value=10_000, step=5_000, key="mkt_vol")
        limit = st.number_input("Max markets", value=50, step=10, key="mkt_limit")
        fetch_btn = st.button("Fetch Markets", use_container_width=True, key="fetch_mkt")

    if fetch_btn or "markets_df" not in st.session_state:
        with st.spinner("Fetching markets from Gamma API…"):
            now = datetime.now(timezone.utc)
            raw: list[dict] = []
            offset = 0
            page_size = 100
            while len(raw) < int(limit) * 3:
                try:
                    page = get(
                        f"{GAMMA_API}/markets",
                        {
                            "active": "true",
                            "closed": "false",
                            "limit": page_size,
                            "offset": offset,
                            "order": "volume24hr",
                            "ascending": "false",
                        },
                    )
                except requests.RequestException as e:
                    st.error(f"API error: {e}")
                    break
                if not page:
                    break
                raw.extend(page)
                offset += page_size
                if len(page) < page_size:
                    break

            rows = []
            for m in raw:
                vol = float(m.get("volume24hr") or 0)
                if vol < min_vol:
                    continue
                outcomes = parse_json_field(m.get("outcomes", []))
                prices = [float(p) for p in parse_json_field(m.get("outcomePrices", []))]
                yes_price = None
                for o, p in zip(outcomes, prices):
                    if str(o).upper() == "YES":
                        yes_price = p
                        break
                if yes_price is None and prices:
                    yes_price = prices[0]

                end_date = m.get("endDate") or m.get("end_date_iso")
                days_left = None
                if end_date:
                    try:
                        end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
                        if end_dt <= now:
                            continue
                        days_left = (end_dt - now).days
                    except ValueError:
                        pass

                rows.append(
                    {
                        "Question": m.get("question", ""),
                        "YES %": f"{yes_price*100:.0f}%" if yes_price is not None else "—",
                        "Prices": price_bar(yes_price) if yes_price is not None else "—",
                        "Vol 24h": f"${vol:,.0f}",
                        "Liquidity": f"${float(m.get('liquidity') or 0):,.0f}",
                        "Days Left": days_left if days_left is not None else "—",
                        "condition_id": m.get("conditionId", ""),
                    }
                )
                if len(rows) >= int(limit):
                    break

            st.session_state.markets_df = pd.DataFrame(rows)
            st.session_state.markets_raw = rows

    df = st.session_state.get("markets_df", pd.DataFrame())
    if not df.empty:
        col1, col2, col3 = st.columns(3)
        col1.metric("Markets loaded", len(df))
        vols = [float(r["Vol 24h"].replace("$", "").replace(",", "")) for r in st.session_state.markets_raw]
        col2.metric("Total 24h volume", f"${sum(vols):,.0f}")
        col3.metric("Avg 24h volume", f"${sum(vols)/len(vols):,.0f}")

        st.divider()
        search = st.text_input("Filter by keyword", placeholder="e.g. election, bitcoin, trump…", key="mkt_search")
        display_df = df[df["Question"].str.contains(search, case=False, na=False)] if search else df
        st.dataframe(display_df.drop(columns=["condition_id"]), use_container_width=True, hide_index=True)

        st.caption(f"Click a row above, then copy the condition_id from below for trading.")
        selected_cid = st.selectbox(
            "Select market (condition_id)",
            options=[""] + [r["condition_id"] for r in st.session_state.markets_raw],
            format_func=lambda cid: next(
                (r["Question"][:80] for r in st.session_state.markets_raw if r["condition_id"] == cid), cid
            ) if cid else "— select —",
            key="mkt_select",
        )
        if selected_cid:
            st.code(selected_cid, language=None)
    else:
        st.info("Click **Fetch Markets** to load data.")


# ── Whale Wallets tab ─────────────────────────────────────────────────────────

with tab_wallets:
    col_l, col_r = st.columns([3, 1])
    with col_l:
        st.subheader("Top Whale Wallets")
    with col_r:
        whale_limit = st.number_input("Wallets to scan", value=80, step=20, key="wh_limit")
        min_trades = st.number_input("Min resolved trades", value=15, step=5, key="wh_min")
        whale_btn = st.button("Analyze Wallets", use_container_width=True, key="fetch_wh")

    st.caption(
        "Scans positions from the data API, finds wallets with the most resolved winning positions. "
        "This may take 30–60 seconds."
    )

    if whale_btn:
        progress = st.progress(0, text="Fetching top positions…")
        try:
            top_positions = get(
                f"{DATA_API}/positions",
                {"limit": 500, "sortBy": "PROFIT", "sortDirection": "DESC"},
            )
        except requests.RequestException as e:
            st.error(f"Data API error: {e}")
            top_positions = []

        seen: set[str] = set()
        addresses: list[str] = []
        for p in top_positions:
            addr = p.get("proxyWallet") or p.get("user")
            if addr and addr not in seen:
                seen.add(addr)
                addresses.append(addr)
            if len(addresses) >= int(whale_limit):
                break

        progress.progress(0.1, text=f"Scoring {len(addresses)} wallets…")
        wallet_rows = []
        for i, addr in enumerate(addresses):
            progress.progress(0.1 + 0.85 * (i / max(len(addresses), 1)), text=f"Wallet {i+1}/{len(addresses)}")
            try:
                positions = get(f"{DATA_API}/positions", {"user": addr, "limit": 200})
                resolved = [
                    p for p in positions
                    if float(p.get("curPrice", 0.5)) in (0.0, 1.0) or p.get("redeemed")
                ]
                if len(resolved) < int(min_trades):
                    continue
                wins = sum(1 for p in resolved if float(p.get("curPrice", 0)) >= 0.99 or p.get("redeemed"))
                profit = sum(float(p.get("cashPnl", 0)) for p in resolved)
                win_rate = wins / len(resolved)
                wallet_rows.append(
                    {
                        "Address": addr[:10] + "…",
                        "Full Address": addr,
                        "Win Rate": win_rate,
                        "Win Rate %": f"{win_rate:.1%}",
                        "Wins / Trades": f"{wins} / {len(resolved)}",
                        "Total Profit": f"${profit:,.2f}",
                        "Profit_raw": profit,
                    }
                )
                time.sleep(0.2)
            except requests.RequestException:
                continue

        progress.progress(1.0, text="Done")
        wallet_rows.sort(key=lambda w: (w["Win Rate"], w["Profit_raw"]), reverse=True)
        st.session_state.wallet_rows = wallet_rows
        st.session_state.wallet_df = pd.DataFrame(
            [{k: v for k, v in r.items() if k not in ("Win Rate", "Profit_raw", "Full Address")} for r in wallet_rows]
        )

    df_w = st.session_state.get("wallet_df", pd.DataFrame())
    if not df_w.empty:
        c1, c2, c3 = st.columns(3)
        rows_w = st.session_state.wallet_rows
        c1.metric("Qualifying wallets", len(rows_w))
        c2.metric("Avg win rate", f"{sum(r['Win Rate'] for r in rows_w)/len(rows_w):.1%}")
        c3.metric("Top wallet profit", max(r["Profit_raw"] for r in rows_w), delta_color="normal")
        st.divider()
        st.dataframe(df_w, use_container_width=True, hide_index=True)
        st.download_button(
            "Download wallet list (JSON)",
            data=json.dumps(
                [{"address": r["Full Address"], "win_rate": r["Win Rate"], "total_profit_usdc": r["Profit_raw"]} for r in rows_w],
                indent=2,
            ),
            file_name="top_wallets.json",
            mime="application/json",
        )
    else:
        st.info("Click **Analyze Wallets** to start. Requires ~30–60 s.")


# ── Opportunities tab ─────────────────────────────────────────────────────────

with tab_opps:
    col_l, col_r = st.columns([3, 1])
    with col_l:
        st.subheader("Trading Opportunities")
    with col_r:
        min_edge = st.slider("Min edge score", 0.01, 0.30, 0.05, 0.01, key="opp_edge")
        min_whales = st.number_input("Min whale count", value=3, step=1, key="opp_whales")
        opp_btn = st.button("Find Opportunities", use_container_width=True, key="fetch_opp")

    if "wallet_rows" not in st.session_state or "markets_raw" not in st.session_state:
        st.warning("Run **Fetch Markets** and **Analyze Wallets** first, then come back here.")
    else:
        if opp_btn:
            wallets = st.session_state.wallet_rows
            markets = st.session_state.markets_raw
            market_ids = {m["condition_id"] for m in markets if m.get("condition_id")}

            progress2 = st.progress(0, text="Scanning whale open positions…")
            consensus: dict[str, dict] = {}
            for i, wallet in enumerate(wallets):
                progress2.progress(i / max(len(wallets), 1), text=f"Wallet {i+1}/{len(wallets)}")
                try:
                    positions = get(
                        f"{DATA_API}/positions",
                        {"user": wallet["Full Address"], "limit": 200, "sizeThreshold": "0.01"},
                    )
                    for pos in positions:
                        cid = pos.get("conditionId") or pos.get("market")
                        if not cid or cid not in market_ids:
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
                    time.sleep(0.15)
                except requests.RequestException:
                    continue

            progress2.progress(1.0, text="Scoring opportunities…")

            opps = []
            mkt_lookup = {m["condition_id"]: m for m in markets}
            for cid, c in consensus.items():
                total = c["yes_whales"] + c["no_whales"]
                if total < int(min_whales):
                    continue
                m = mkt_lookup.get(cid)
                if not m:
                    continue

                yes_whale = c["yes_whales"] / total
                outcomes = m.get("Outcomes_raw", []) or [o for o in ["YES", "NO"]]
                prices_raw = m.get("Prices_raw", [])
                # derive from display fields
                yes_price_str = m.get("YES %", "50%").replace("%", "")
                try:
                    yes_price = float(yes_price_str) / 100
                except ValueError:
                    continue

                edge = yes_whale - yes_price
                if abs(edge) < min_edge:
                    continue

                opps.append(
                    {
                        "Rec": "BUY YES" if edge > 0 else "BUY NO",
                        "Edge": edge,
                        "Edge Score": f"{edge:+.3f}",
                        "Current YES": f"{yes_price:.2f}",
                        "Whale YES": f"{yes_whale:.2f}",
                        "# Whales": total,
                        "Vol 24h": m.get("Vol 24h", "—"),
                        "Days Left": m.get("Days Left", "—"),
                        "Question": m.get("Question", "")[:70],
                        "condition_id": cid,
                    }
                )

            opps.sort(key=lambda o: abs(o["Edge"]), reverse=True)
            st.session_state.opps = opps

        opps = st.session_state.get("opps")
        if opps is None:
            st.info("Click **Find Opportunities** to cross-reference whale positions with markets.")
        elif not opps:
            st.warning(f"No opportunities found with edge ≥ {min_edge:.0%} and ≥ {min_whales} whales. Try lowering thresholds.")
        else:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Opportunities found", len(opps))
            yes_opps = [o for o in opps if o["Rec"] == "BUY YES"]
            no_opps = [o for o in opps if o["Rec"] == "BUY NO"]
            c2.metric("BUY YES signals", len(yes_opps))
            c3.metric("BUY NO signals", len(no_opps))
            c4.metric("Max edge", f"{max(abs(o['Edge']) for o in opps):.1%}")

            st.divider()
            st.markdown("**Top opportunities** — sorted by absolute edge score")

            for o in opps[:15]:
                with st.container():
                    a, b, c, d, e = st.columns([3, 1, 1, 1, 1])
                    a.write(f"**{o['Question']}**")
                    rec_html = (
                        f"<span class='badge-yes'>BUY YES</span>"
                        if o["Rec"] == "BUY YES"
                        else f"<span class='badge-no'>BUY NO</span>"
                    )
                    b.markdown(rec_html, unsafe_allow_html=True)
                    edge_class = "edge-positive" if o["Edge"] > 0 else "edge-negative"
                    c.markdown(f"<span class='{edge_class}'>edge {o['Edge Score']}</span>", unsafe_allow_html=True)
                    d.write(f"price {o['Current YES']} → whale {o['Whale YES']}")
                    e.write(f"{o['# Whales']} whales • {o['Days Left']}d left")
                    st.divider()

            st.download_button(
                "Download opportunities (JSON)",
                data=json.dumps(
                    [{k: v for k, v in o.items() if k != "Edge"} for o in opps],
                    indent=2,
                ),
                file_name="opportunities.json",
                mime="application/json",
            )


# ── Trade tab ─────────────────────────────────────────────────────────────────

with tab_trade:
    st.subheader("Place a Trade")

    env_keys = ["POLYMARKET_API_KEY", "POLYMARKET_API_SECRET", "POLYMARKET_API_PASSPHRASE", "PRIVATE_KEY"]
    missing_env = [k for k in env_keys if not os.environ.get(k)]
    if missing_env:
        st.warning(
            f"Missing environment variables: **{', '.join(missing_env)}**\n\n"
            "Set them before trading. Dry-run mode works without credentials."
        )

    with st.form("trade_form"):
        st.markdown("#### Order Details")

        condition_id = st.text_input(
            "Condition ID (0x…)",
            placeholder="0xabc123…",
            help="From the Markets tab or opportunities.json",
        )

        col1, col2 = st.columns(2)
        with col1:
            outcome = st.selectbox("Outcome to buy", ["YES", "NO"])
            amount = st.number_input("Amount (USDC)", min_value=1.0, max_value=10_000.0, value=20.0, step=5.0)
        with col2:
            use_limit = st.checkbox("Use limit price", value=False)
            limit_price = st.number_input(
                "Limit price (0–1)", min_value=0.01, max_value=0.99, value=0.50, step=0.01,
                disabled=not use_limit,
            )
            dry_run = st.checkbox("Dry run (no real order)", value=True)

        submitted = st.form_submit_button("Place Order", use_container_width=True)

    if submitted:
        if not condition_id.startswith("0x"):
            st.error("Condition ID must start with 0x")
        else:
            # Resolve token ID and show order book
            with st.spinner("Fetching market info…"):
                try:
                    market_info = get(f"{CLOB_API}/markets/{condition_id}")
                    tokens = market_info.get("tokens", [])
                    token_id = None
                    for tok in tokens:
                        if tok.get("outcome", "").upper() == outcome:
                            token_id = tok["token_id"]
                            break
                    if not token_id and tokens:
                        token_id = tokens[0 if outcome == "YES" else 1]["token_id"]

                    if token_id:
                        book = get(f"{CLOB_API}/book", {"token_id": token_id})
                        asks = book.get("asks", [])
                        bids = book.get("bids", [])
                        best_ask = float(asks[0]["price"]) if asks else None
                        best_bid = float(bids[0]["price"]) if bids else None
                    else:
                        best_ask = best_bid = None

                except requests.RequestException as e:
                    st.error(f"Could not fetch market: {e}")
                    market_info = {}
                    best_ask = best_bid = None

            price = limit_price if use_limit else (best_ask + 0.01 if best_ask else 0.50)
            price = min(price, 0.99)
            size = round(amount / price, 4)
            cost = round(price * size, 4)
            fee = round(cost * 0.02, 4)

            st.divider()
            st.markdown("#### Order Preview")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Outcome", outcome)
            col2.metric("Price", f"{price:.4f}")
            col3.metric("Tokens", f"{size:.2f}")
            col4.metric("Cost (inc. 2% fee)", f"${cost + fee:.2f}")

            if best_bid and best_ask:
                st.caption(f"Order book: best bid {best_bid:.4f} / best ask {best_ask:.4f}")

            if dry_run:
                st.success(
                    f"**[DRY RUN]** Would buy {size} {outcome} tokens @ {price:.4f} "
                    f"(${cost:.2f} + ${fee:.2f} fee) on market `{condition_id[:20]}…`"
                )
            else:
                if missing_env:
                    st.error("Cannot place real order — missing environment variables listed above.")
                else:
                    with st.spinner("Placing order…"):
                        try:
                            from py_clob_client.client import ClobClient
                            from py_clob_client.clob_types import ApiCreds, OrderArgs, OrderType

                            creds = ApiCreds(
                                api_key=os.environ["POLYMARKET_API_KEY"],
                                api_secret=os.environ["POLYMARKET_API_SECRET"],
                                api_passphrase=os.environ["POLYMARKET_API_PASSPHRASE"],
                            )
                            client = ClobClient(
                                host=CLOB_API,
                                key=os.environ["PRIVATE_KEY"],
                                chain_id=137,
                                creds=creds,
                            )
                            result = client.create_and_post_order(
                                OrderArgs(token_id=token_id, price=price, size=size, side="BUY"),
                                OrderType.GTC,
                            )
                            order_id = result.get("orderID") or result.get("id")
                            st.success(f"Order placed! ID: `{order_id}`")
                            st.json(result)
                        except ImportError:
                            st.error("py-clob-client not installed. Run: `pip install py-clob-client`")
                        except Exception as e:
                            st.error(f"Order failed: {e}")
