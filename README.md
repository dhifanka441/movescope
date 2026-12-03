# MoveScope — why did this Solana token move?

MoveScope is an AI agent that answers one question with receipts:
**"Why did this Solana token move?"**

Give it a token mint (or let it pick the top trending Solana token)
and it fetches live market and onchain data, then decomposes the move
over the window (1h or 24h) into:

- **Market beta** — what SOL itself did over the same window
- **Volume abnormality** — the token's volume vs its own baseline
- **Buy/sell pressure** — buys vs sells and unique traders in its pools
- **Liquidity & concentration** — how deep the pools are, and how much
  sits in the single largest pool
- **Token-specific residual** — whatever the market cannot explain

Every figure in the report cites the exact endpoint it came from and
when it was fetched. And MoveScope **refuses to invent causes**: if
the data shows no identifiable driver, the report says exactly that.
No news scraping, no sentiment guesses, no hallucinated catalysts.

Sample output (live runs, 2026-12-03):

- **Warren** (the `--trending` pick): **+186.94%** over 24h while
  SOL moved **-2.50%** — a token-specific residual of **+189.44%**,
  classified a **token-specific move**, on $7.60M of window volume
  with buy-tilted pool flow (1.37 buys per sell, 18,375 unique
  traders) — see `samples/sample-trending-warren-24h.html`.
- **JUP** (by mint, keyless): **-3.37%** over 24h with SOL at
  -2.34%, classified a **market-led move** — most of the drop was
  the market, not the token. The mint was not in the keyless
  trending/new pool lists, so its pool data came via the disclosed
  GeckoTerminal fallback — see `samples/sample-jup-fallback-24h.html`.

Built for the **Long Tail hackathon** (CoinGecko API × Superteam
Earn), **AI Agents with CoinGecko Data** track.

## What makes this different

- **MoveScope explains price moves. It is not an LP
  calculator** — for position testing, see **PoolMath**, a
  separate project by the same author in the Trading & Financial
  Markets track. Different question (a token mint, not a pool),
  different math (SOL beta + token-specific residual attribution,
  not impermanent loss), different track.
- Most AI token explainers (e.g. Surf AI) are **LLM narrative
  research**: they read news and social catalysts and always
  produce a story for why a token moved. MoveScope uses no
  narrative sources at all.
- MoveScope is **purely quantitative**: the move is decomposed
  into SOL beta plus a token-specific residual, with volume,
  buy/sell pressure and liquidity measured against the token's
  own baselines.
- **Every figure is traceable** to a specific CoinGecko API
  response, cited in the report with its fetch timestamp — the
  attribution math uses only those responses.
- When the data doesn't support a cause, MoveScope explicitly
  reports **"no identifiable driver"** instead of inventing one —
  an answer most explainers are not built to give.

## Setup

Requirements: Python 3.11+ (standard library only — no dependencies
to install).

```bash
git clone <this repo>
cd movescope
cp .env.example .env        # optional; see below
set -a; source .env; set +a # load the env vars into your shell
```

Configuration (all optional):

| Variable | Meaning |
| --- | --- |
| `COINGECKO_API_KEY` | CoinGecko Pro/Analyst API key. When set, all CoinGecko calls switch to `https://pro-api.coingecko.com` with this key. When unset, MoveScope runs keyless (see below). |
| `SOLANA_RPC_URL` | Solana JSON-RPC endpoint. Defaults to the public mainnet RPC. |

Run it:

```bash
python3 run.py <SOLANA_MINT_ADDRESS>            # 24h window
python3 run.py <SOLANA_MINT_ADDRESS> --window 1h
python3 run.py --trending                       # top trending Solana token
python3 run.py --trending --out out --serve 8000  # browse the report
```

Outputs land in `out/` (or `--out DIR`): `report.json` (canonical,
machine-readable) and `report.html` (a static page you can open,
host, or screenshot). Responses are cached for 120 s in `cache/` to
respect the keyless rate limit; `--no-cache` forces fresh fetches.

## How CoinGecko API is used

CoinGecko is MoveScope's market-data backbone. All access goes
through one client module (`movescope/coingecko.py`) — the API-key
switch lives in exactly one place there.

| Endpoint | Used for |
| --- | --- |
| `GET /coins/markets` (ids: bitcoin, solana) | Beta context: BTC and SOL % change over 1h/24h |
| `GET /global` | Whole-market context (total market-cap change) |
| `GET /onchain/networks/solana/trending_pools` | `--trending` pick; keyless pool discovery |
| `GET /onchain/networks/solana/new_pools` | Keyless pool discovery for recent tokens |
| `GET /onchain/networks/solana/tokens/{mint}/pools` | The token's pools: price change, volume, transactions, reserves per window (with API key) |
| `GET /onchain/networks/solana/tokens/{mint}` | Token metadata (with API key) |

Attribution math is computed only from these responses: pool
aggregates (`price_change_percentage`, `volume_usd`, `transactions`
per m5–h24 window) and market beta. The formulas are stated in every
report's Method section.

**Keyless mode.** With no API key, the classic endpoints and pool
*list* endpoints answer, but per-address onchain endpoints return
HTTP 401 (and list pagination beyond page 1 is key-only). So keyless
MoveScope scans the trending/new pool lists for the mint; if the mint
is not listed there, it falls back to the **GeckoTerminal public
API** — CoinGecko's onchain data product serving the same data — and
says so in the report's coverage note and source list. Set
`COINGECKO_API_KEY` and every call goes to CoinGecko directly.

Data attribution: every report page carries "Data from CoinGecko
API", and the JSON report lists every source URL with its fetch
timestamp.

## How Solana is used

MoveScope reads the chain itself (public Solana JSON-RPC,
`movescope/solana.py`) for facts no market API can provide:

- `getAccountInfo` (jsonParsed) on the mint: decimals, total supply,
  and whether **mint authority** and **freeze authority** still exist
  or were revoked — a real risk signal for any token.
- `getTokenSupply`: circulating/total supply cross-check.
- `getTokenLargestAccounts` (best effort): top-1 and top-10 holder
  concentration. The public RPC rate-limits this method hard, so when
  the chain refuses, the report states concentration is *unavailable*
  rather than estimating it. (Largest accounts include pool vaults,
  so when present the figure is labelled an upper bound.)

Solana is also the subject of the analysis itself: every pool,
price and transaction figure is Solana onchain DEX data served by
CoinGecko's onchain endpoints.

## What MoveScope will not do

- It will not name a cause (news, tweets, "whales") that is not in
  the fetched data.
- It will not fill gaps with estimates: missing data is reported as
  missing, with the reason.
- It holds no keys, signs nothing, and moves no funds. It is a
  read-only analyst.

## Project layout

```
run.py                  CLI entry point
movescope/
  coingecko.py          CoinGecko client (the one API-key switch)
  solana.py             Solana RPC reads
  analyze.py            Attribution engine (deterministic rules)
  report.py             JSON + static HTML rendering
  cli.py                Orchestration
samples/                Real sample runs (JSON + HTML)
```

## Status

Phase 1 (working core) — built from 1 Dec 2026 for the hackathon.
Next: Analyst-key integration test, hosted live demo, screenshots,
demo video.
