"""MoveScope attribution engine.

Given a Solana token's pools (CoinGecko onchain data), market context
(BTC / SOL / global), and onchain mint facts (Solana RPC), decompose a
price move over a window into:

  token move  =  market beta (SOL over the same window)  +  residual

and test the residual against volume abnormality, buy/sell pressure,
liquidity depth and pool concentration. Every finding carries the
exact figures it rests on. The rules are deterministic and stated in
the report itself. When no component explains the move, the verdict
says so — MoveScope does not invent causes (no "news", no "sentiment",
nothing that is not in the fetched data).
"""

from datetime import datetime, timezone

WINDOWS = {"1h": ("h1", "pct_1h"), "24h": ("h24", "pct_24h")}
VOL_KEYS = ["m5", "m15", "m30", "h1", "h6", "h24"]


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalize_pool(raw):
    a = raw.get("attributes", {})
    rel = raw.get("relationships", {})

    def mint_of(side):
        rid = (rel.get(side, {}).get("data") or {}).get("id", "")
        return rid.split("_", 1)[1] if "_" in rid else rid

    return {
        "address": a.get("address"),
        "name": a.get("name"),
        "dex": (rel.get("dex", {}).get("data") or {}).get("id"),
        "created_at": a.get("pool_created_at"),
        "base_mint": mint_of("base_token"),
        "quote_mint": mint_of("quote_token"),
        "price_usd": _f(a.get("base_token_price_usd")),
        "reserve_usd": _f(a.get("reserve_in_usd")),
        "fdv_usd": _f(a.get("fdv_usd")),
        "market_cap_usd": _f(a.get("market_cap_usd")),
        "pct": {k: _f((a.get("price_change_percentage") or {}).get(k))
                for k in VOL_KEYS},
        "vol": {k: _f((a.get("volume_usd") or {}).get(k))
                for k in VOL_KEYS},
        "txns": a.get("transactions") or {},
    }


def _pct(x):
    return "n/a" if x is None else f"{x:+.2f}%"


def _usd(x):
    if x is None:
        return "n/a"
    if x >= 1_000_000:
        return f"${x/1_000_000:,.2f}M"
    if x >= 1_000:
        return f"${x/1_000:,.0f}"
    return f"${x:,.2f}"


def analyze(meta, pools, beta, global_change_24h, onchain, window="24h",
            pool_coverage_note=""):
    """Build the attribution report dict. Pure function of its inputs."""
    wkey, beta_key = WINDOWS[window]
    pools = sorted(pools, key=lambda p: p["reserve_usd"] or 0, reverse=True)
    top = pools[0] if pools else None
    findings = []

    token_pct = top["pct"][wkey] if top else None
    sol_pct = beta["sol"][beta_key] if beta else None
    btc_pct = beta["btc"][beta_key] if beta else None

    total_vol = None
    if top:
        total_vol = sum(p["vol"][wkey] or 0 for p in pools)
    top_vol_share = None
    if top and total_vol:
        top_vol_share = 100.0 * (top["vol"][wkey] or 0) / total_vol
    total_reserve = sum(p["reserve_usd"] or 0 for p in pools) if pools else None
    top_reserve_share = None
    if top and total_reserve:
        top_reserve_share = 100.0 * (top["reserve_usd"] or 0) / total_reserve

    # --- volume abnormality, from the aggregates themselves ---------
    spike = None
    spike_basis = ""
    if top and top["vol"]["h24"]:
        if window == "1h" and top["vol"]["h1"] is not None:
            spike = top["vol"]["h1"] / (top["vol"]["h24"] / 24.0)
            spike_basis = "last-1h volume vs the average hour of the last 24h"
        elif window == "24h" and top["vol"]["h1"] is not None:
            spike = (top["vol"]["h1"] / top["vol"]["h24"]) * 24.0
            spike_basis = ("last-1h volume share of the 24h total, "
                           "scaled so 1.0 = perfectly uniform flow")

    tx = (top["txns"].get(wkey) or {}) if top else {}
    buys, sells = tx.get("buys"), tx.get("sells")
    buy_ratio = (buys / sells) if buys and sells else None

    # --- decomposition ----------------------------------------------
    beta_pp = sol_pct
    residual_pp = None
    if token_pct is not None and sol_pct is not None:
        residual_pp = token_pct - sol_pct

    classification = "insufficient data"
    if token_pct is not None and residual_pp is not None:
        if abs(token_pct) < 3:
            classification = "no significant move"
        elif abs(beta_pp) >= 0.6 * abs(token_pct) and \
                (beta_pp > 0) == (token_pct > 0):
            classification = "market-led move"
        elif abs(residual_pp) >= 0.6 * abs(token_pct):
            classification = "token-specific move"
        else:
            classification = "mixed market + token-specific move"

    # --- findings -----------------------------------------------------
    if top is None:
        findings.append({
            "kind": "gap", "title": "No pool data available",
            "detail": "No CoinGecko pool data could be fetched for this "
                      "mint, so no attribution is possible. MoveScope "
                      "reports the gap instead of guessing.",
            "evidence": []})
    else:
        findings.append({
            "kind": "decomposition",
            "title": f"Move decomposition over {window}",
            "detail": (f"Token {_pct(token_pct)} = SOL beta "
                       f"{_pct(beta_pp)} + token-specific residual "
                       f"{_pct(residual_pp)}. BTC moved {_pct(btc_pct)} "
                       f"and the total crypto market cap moved "
                       f"{_pct(global_change_24h)} over 24h (context)."),
            "evidence": [["token change", _pct(token_pct)],
                         ["SOL change (beta)", _pct(sol_pct)],
                         ["residual", _pct(residual_pp)],
                         ["classification", classification]]})
        if spike is not None:
            hot = spike >= 2.0
            findings.append({
                "kind": "volume",
                "title": ("Abnormal volume in the reference pool"
                          if hot else "Volume near its own baseline"),
                "detail": (f"Volume intensity is {spike:.2f}x "
                           f"({spike_basis}). Window volume across "
                           f"{len(pools)} listed pool(s): "
                           f"{_usd(total_vol)}."),
                "evidence": [["volume intensity", f"{spike:.2f}x"],
                             [f"volume {window} (all pools)",
                              _usd(total_vol)],
                             [f"volume {window} (reference pool)",
                              _usd(top['vol'][wkey])]]})
        if buy_ratio is not None:
            findings.append({
                "kind": "flow",
                "title": "Buy/sell pressure in the reference pool",
                "detail": (f"{buys} buys vs {sells} sells "
                           f"({buy_ratio:.2f} buys per sell), "
                           f"{tx.get('unique_traders', 'n/a')} unique "
                           f"traders in the window."),
                "evidence": [["buys", str(buys)], ["sells", str(sells)],
                             ["buy ratio", f"{buy_ratio:.2f}"],
                             ["unique traders",
                              str(tx.get("unique_traders", "n/a"))]]})
        findings.append({
            "kind": "liquidity",
            "title": "Liquidity depth and pool concentration",
            "detail": (f"Reference pool ({top['name']} on {top['dex']}) "
                       f"holds {_usd(top['reserve_usd'])} of "
                       f"{_usd(total_reserve)} total listed liquidity "
                       f"({top_reserve_share:.1f}%) and "
                       f"{top_vol_share:.1f}% of window volume."),
            "evidence": [["reference pool reserve",
                          _usd(top["reserve_usd"])],
                         ["top-pool reserve share",
                          f"{top_reserve_share:.1f}%"],
                         ["top-pool volume share",
                          f"{top_vol_share:.1f}%"],
                         ["pools listed", str(len(pools))]]})
        if (top["reserve_usd"] or 0) < 100_000:
            findings.append({
                "kind": "flag",
                "title": "Thin liquidity amplifies moves",
                "detail": ("Reference-pool liquidity under $100k means "
                           "modest order flow moves the price a lot; "
                           "part of this move may be mechanical slippage "
                           "rather than new information."),
                "evidence": [["reference pool reserve",
                              _usd(top["reserve_usd"])]]})
        if top["created_at"]:
            created = datetime.fromisoformat(
                top["created_at"].replace("Z", "+00:00"))
            age_h = (datetime.now(timezone.utc) - created).total_seconds() / 3600
            win_h = 1 if window == "1h" else 24
            if age_h < win_h:
                findings.append({
                    "kind": "flag",
                    "title": "Pool is younger than the window",
                    "detail": (f"The reference pool was created "
                               f"{age_h:.1f}h ago, so the {window} "
                               f"figures cover its whole life, not a "
                               f"full {window} of trading."),
                    "evidence": [["pool created", top["created_at"]],
                                 ["pool age", f"{age_h:.1f}h"]]})
        if classification in ("token-specific move",
                              "mixed market + token-specific move") \
                and (spike is None or spike < 2.0) \
                and (buy_ratio is None or 0.8 <= buy_ratio <= 1.25):
            findings.append({
                "kind": "gap",
                "title": "No identifiable driver in the available data",
                "detail": ("The residual move is real, but neither "
                           "abnormal volume nor one-sided buy/sell "
                           "pressure shows up in the fetched data. "
                           "MoveScope does not invent a cause (news, "
                           "social posts and whale wallets are outside "
                           "this data), so the driver is reported as "
                           "unidentified."),
                "evidence": [["residual", _pct(residual_pp)],
                             ["volume intensity",
                              "n/a" if spike is None else f"{spike:.2f}x"],
                             ["buy ratio",
                              "n/a" if buy_ratio is None
                              else f"{buy_ratio:.2f}"]]})

    if onchain:
        auth = []
        auth.append("mint authority: "
                    + ("none (revoked)" if not onchain["mint_authority"]
                       else onchain["mint_authority"]))
        auth.append("freeze authority: "
                    + ("none (revoked)" if not onchain["freeze_authority"]
                       else onchain["freeze_authority"]))
        ev = [["decimals", str(onchain["decimals"])],
              ["total supply", f"{onchain['supply_ui']:,.2f}"]]
        if onchain.get("largest"):
            lg = onchain["largest"]
            ev += [["largest account share (upper bound, incl. pool "
                    "vaults)", f"{lg['top1_pct']:.2f}%"],
                   ["top-10 accounts share",
                    f"{lg['top10_pct']:.2f}%"]]
        else:
            ev.append(["holder concentration",
                       "unavailable — public RPC rate-limits "
                       "getTokenLargestAccounts"])
        findings.append({
            "kind": "onchain", "title": "Onchain mint facts (Solana RPC)",
            "detail": "; ".join(auth) + ".",
            "evidence": ev})

    headline = {
        "no significant move":
            f"{meta['symbol']} barely moved over {window} "
            f"({_pct(token_pct)}); nothing to explain.",
        "market-led move":
            f"{meta['symbol']} moved {_pct(token_pct)} over {window}, "
            f"mostly with the market: SOL itself moved {_pct(sol_pct)}.",
        "token-specific move":
            f"{meta['symbol']} moved {_pct(token_pct)} over {window} "
            f"while SOL moved {_pct(sol_pct)} — a token-specific move "
            f"of {_pct(residual_pp)}.",
        "mixed market + token-specific move":
            f"{meta['symbol']} moved {_pct(token_pct)} over {window}: "
            f"{_pct(sol_pct)} came with SOL, {_pct(residual_pp)} is "
            f"token-specific.",
        "insufficient data":
            f"Not enough data to attribute {meta['symbol']}'s move.",
    }[classification]

    return {
        "token": meta,
        "window": window,
        "generated_at_utc": datetime.now(timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "classification": classification,
        "headline": headline,
        "decomposition": {
            "token_change_pct": token_pct,
            "sol_change_pct": sol_pct,
            "btc_change_pct": btc_pct,
            "global_mcap_change_24h_pct": global_change_24h,
            "beta_component_pp": beta_pp,
            "residual_pp": residual_pp,
            "volume_window_usd_all_pools": total_vol,
            "volume_intensity_x": spike,
            "buy_ratio": buy_ratio,
            "reference_pool": None if top is None else {
                "address": top["address"], "name": top["name"],
                "dex": top["dex"], "reserve_usd": top["reserve_usd"],
                "reserve_share_pct": top_reserve_share,
                "volume_share_pct": top_vol_share},
            "pools_considered": len(pools),
            "pool_coverage_note": pool_coverage_note,
        },
        "findings": findings,
        "method": [
            "Beta = SOL's % change over the same window (CoinGecko "
            "/coins/markets); residual = token change - beta.",
            "Volume intensity compares the last hour's volume with "
            "the 24h average hour (CoinGecko onchain pool aggregates).",
            "Reference pool = the token's largest pool by reserve; "
            "volume totals sum every listed pool.",
            "No news, social or wallet data is used; a move with no "
            "signal in this data is reported as unidentified.",
        ],
    }
