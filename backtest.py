#!/usr/bin/env python3
"""
Honest check of the scoring: does it rank real winning lines above random ones?

For each of the last N draws it rebuilds the scores using only earlier draws,
then places the real winning line inside a pool of random tickets.
If the scoring could predict anything, winners would sit near the top (well
above the 50th percentile). Pure chance gives ~50.

  .venv/bin/python backtest.py              # last 200 draws
  .venv/bin/python backtest.py --draws 400 --pool 3000
"""

from __future__ import annotations

import argparse
import json
import statistics
from datetime import date
from pathlib import Path

import hybrid_seasonal_draw as h


def main() -> None:
    here = Path(__file__).parent
    ap = argparse.ArgumentParser(description="Walk-forward test of the wild scoring")
    ap.add_argument("--draws", type=int, default=200)
    ap.add_argument("--pool", type=int, default=1500)
    args = ap.parse_args()

    draws = json.loads((here / "euromillions_last_5_years.json").read_text())["draws"]
    seasonal = json.loads((here / "seasonal_analysis.json").read_text())
    real_random_ticket = h.random_valid_ticket
    n = min(args.draws, len(draws) - 200)
    percentiles: list[float] = []
    top_hits: list[int] = []

    for i in range(n):
        actual, history = draws[i], draws[i + 1 :]
        month, half, _ = h.play_calendar(date.fromisoformat(actual["date"]))
        ctx = h.build_seasonal_context(seasonal, month, half)
        first = [True]

        def ticket(*a, **k):  # put the real winner into the pool once
            if first[0]:
                first[0] = False
                return list(actual["numbers"]), list(actual["stars"])
            return real_random_ticket(*a, **k)

        h.random_valid_ticket = ticket
        pool, *_ = h.build_seasonal_fusion_pool(
            history, args.pool, 0, 0.97, ctx, 1.0,
            position_filter=False, long_due_gap=15, horoscope_hard=False,
            loose_shape=True, wild_shape=True, soft_long_due=True,
            dead_random_weight=2.2,
        )
        key = (actual["numbers"], actual["stars"])
        rank = next(j for j, c in enumerate(pool) if (c[1], c[2]) == key)
        percentiles.append(100 * (1 - rank / len(pool)))
        best = next(c for c in pool if (c[1], c[2]) != key)
        top_hits.append(len(set(best[1]) & set(actual["numbers"])))
    h.random_valid_ticket = real_random_ticket

    print(f"Draws tested: {n}  (pool {args.pool} random tickets each)")
    print(f"Winning line's average position: {statistics.mean(percentiles):.1f}th percentile (chance = 50)")
    print(f"Winners scored in the top 10%: {100 * sum(p >= 90 for p in percentiles) / n:.1f}% (chance = 10)")
    print(f"Main numbers matched by the top-scored line: {statistics.mean(top_hits):.2f} per draw (chance = 0.50)")


if __name__ == "__main__":
    main()
