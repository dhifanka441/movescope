#!/usr/bin/env python3
"""MoveScope entry point.

    python3 run.py <SOLANA_MINT> [--window 1h|24h] [--out DIR]
    python3 run.py --trending

Writes report.json and report.html into the output dir (default out/).
See README.md for setup and how the data is used.
"""
from movescope.cli import main

if __name__ == "__main__":
    main()
