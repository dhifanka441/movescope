"""MoveScope CLI: `python3 run.py <MINT>` or `python3 run.py --trending`.

Fetch order and data strategy
-----------------------------
1. Market context (beta): CoinGecko /coins/markets + /global — keyless.
2. Token pools:
   - With COINGECKO_API_KEY: CoinGecko per-token pools endpoint.
   - Keyless: scan CoinGecko trending-pool pages (1-3) and new-pool
     pages (1-2) for the mint — the per-token endpoint is 401 keyless.
     If the mint is not in those lists, fall back to the GeckoTerminal
     public API (disclosed in the report's sources and coverage note).
3. Onchain facts: Solana public RPC (mint info, supply; holder
   concentration best-effort).
4. Attribution (analyze.py) -> report.json + report.html.
"""

import argparse
import json
import sys
from pathlib import Path

from .analyze import analyze, normalize_pool
from .coingecko import CoinGeckoClient, CoinGeckoError
from .report import render_html, to_json
from .solana import SolanaRPC


def _symbol_from_pool_name(name):
    return name.split("/")[0].strip() if name else "?"


def fetch_pools_keyless(client, mint):
    """Find a mint's pools in the keyless CoinGecko pool lists.

    Returns (pools, coverage_note, token_info_or_None).
    """
    found = []
    for kind, fn, pages in (("trending", client.trending_pools, 3),
                            ("new", client.new_pools, 2)):
        for page in range(1, pages + 1):
            try:
                data = fn(page)
            except CoinGeckoError:
                # Keyless quirk (verified 2026-12-02): page 1 of the
                # pool lists answers keyless, deeper pages return 401.
                # Treat that as the end of the keyless list.
                break
            for raw in data.get("data", []):
                p = normalize_pool(raw)
                if mint in (p["base_mint"], p["quote_mint"]):
                    found.append(p)
            if found:
                break
        if found:
            break
    if found:
        note = (f"Keyless mode: pool(s) found in CoinGecko's {kind} "
                f"pool list; the per-token pools endpoint requires an "
                f"API key, so pool coverage may be partial.")
        return found, note, None
    # Fallback: GeckoTerminal public API (CoinGecko's onchain product).
    pools = [normalize_pool(r)
             for r in client.gt_token_pools(mint).get("data", [])]
    info = None
    try:
        info = client.gt_token_info(mint).get("data", {}) \
            .get("attributes", {})
    except CoinGeckoError:
        info = None
    note = ("Keyless mode: mint not present in CoinGecko's trending/"
            "new pool lists, so pools came from the GeckoTerminal "
            "public API (CoinGecko's onchain data product). With an "
            "API key, MoveScope uses api.coingecko.com directly.")
    return pools, note, info


def fetch_pools_keyed(client, mint):
    pools = [normalize_pool(r)
             for r in client.token_pools_keyed(mint).get("data", [])]
    info = None
    try:
        info = client.token_info_keyed(mint).get("data", {}) \
            .get("attributes", {})
    except CoinGeckoError:
        info = None
    return pools, "CoinGecko per-token pools endpoint (API key).", info


def pick_trending(client):
    data = client.trending_pools(1)
    best, best_vol = None, -1.0
    for raw in data.get("data", []):
        p = normalize_pool(raw)
        v = p["vol"]["h24"] or 0
        if p["pct"]["h24"] is not None and v > best_vol:
            best, best_vol = p, v
    if best is None:
        raise SystemExit("No trending Solana pool with usable data.")
    return best["base_mint"], best


def run(mint=None, trending=False, window="24h", out_dir="out",
        use_cache=True, cache_ttl=120):
    root = Path(__file__).resolve().parent.parent
    client = CoinGeckoClient(cache_dir=root / "cache",
                             cache_ttl=cache_ttl, use_cache=use_cache)
    rpc = SolanaRPC()

    trending_pool = None
    if trending:
        mint, trending_pool = pick_trending(client)
        print(f"Trending pick: {trending_pool['name']} "
              f"(mint {mint})")

    # 1) beta context
    markets = client.markets_beta()
    beta = {}
    for row in markets:
        beta[row["id"]] = {
            "pct_1h": row.get("price_change_percentage_1h_in_currency"),
            "pct_24h": row.get("price_change_percentage_24h_in_currency"),
            "price": row.get("current_price")}
    beta = {"btc": beta.get("bitcoin", {}), "sol": beta.get("solana", {})}
    glob = client.global_market().get("data", {})
    global_change = glob.get("market_cap_change_percentage_24h_usd")

    # 2) token pools + metadata
    info = None
    if client.api_key:
        try:
            pools, coverage, info = fetch_pools_keyed(client, mint)
        except CoinGeckoError as e:
            print(f"Keyed fetch failed ({e}); falling back to keyless.",
                  file=sys.stderr)
            pools, coverage, info = fetch_pools_keyless(client, mint)
    else:
        pools, coverage, info = fetch_pools_keyless(client, mint)
    if trending_pool is not None and not pools:
        pools, coverage = [trending_pool], "Trending pool list, page 1."

    meta = {"address": mint, "name": mint[:8] + "…", "symbol": "?"}
    if info:
        meta["name"] = info.get("name") or meta["name"]
        meta["symbol"] = info.get("symbol") or meta["symbol"]
    if pools:
        top = max(pools, key=lambda p: p["reserve_usd"] or 0)
        if meta["symbol"] == "?":
            meta["symbol"] = _symbol_from_pool_name(top["name"])
        if meta["name"].endswith("…"):
            meta["name"] = top["name"].split("/")[0].strip()

    # 3) onchain facts
    onchain = None
    try:
        onchain = rpc.mint_info(mint)
        onchain["largest"] = rpc.largest_accounts(
            mint, onchain["supply_ui"])
    except RuntimeError as e:
        print(f"Solana RPC read failed: {e}", file=sys.stderr)

    # 4) attribution + render
    report = analyze(meta, pools, beta, global_change, onchain,
                     window=window, pool_coverage_note=coverage)
    report["sources"] = client.sources + rpc.sources

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(to_json(report))
    (out / "report.html").write_text(render_html(report))
    print(report["headline"])
    print(f"Classification: {report['classification']}")
    print(f"Wrote {out / 'report.json'} and {out / 'report.html'}")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="MoveScope — why did this Solana token move?")
    ap.add_argument("mint", nargs="?",
                    help="Solana token mint address")
    ap.add_argument("--trending", action="store_true",
                    help="pick the top trending Solana token instead")
    ap.add_argument("--window", choices=["1h", "24h"], default="24h")
    ap.add_argument("--out", default="out", help="output directory")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--serve", type=int, metavar="PORT",
                    help="after writing, serve the output dir locally")
    args = ap.parse_args(argv)
    if not args.mint and not args.trending:
        ap.error("give a mint address or --trending")
    run(mint=args.mint, trending=args.trending, window=args.window,
        out_dir=args.out, use_cache=not args.no_cache)
    if args.serve:
        import http.server
        import functools
        handler = functools.partial(
            http.server.SimpleHTTPRequestHandler, directory=args.out)
        print(f"Serving {args.out} at http://127.0.0.1:{args.serve}/"
              f"report.html (Ctrl+C to stop)")
        http.server.ThreadingHTTPServer(
            ("127.0.0.1", args.serve), handler).serve_forever()


if __name__ == "__main__":
    main()
