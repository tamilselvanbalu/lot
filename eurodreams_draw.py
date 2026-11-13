#!/usr/bin/env python3
"""
EuroDreams line from the same Dhanu/Moola + live Ireland sky pools.

Format (Ireland): 6 mains from 1–40 + 1 Dream Number from 1–5.
Draws: Monday & Thursday. Soft preference only — odds unchanged.
"""

from __future__ import annotations

import argparse
import random
import secrets
from datetime import date
from pathlib import Path

from horoscope_align import horoscope_draw_pools, resolve_horoscope_profile
from natal_birth import NATAL
from seasonal_scoring import parse_play_date
from vedic_transit import PLANET_DIGITS, compute_sky, judge_for_moola_sagittarius

MAIN_PICK = 6
MAIN_MAX = 40
DREAM_MIN, DREAM_MAX = 1, 5


def dream_from_sky(sky, judgment: dict) -> int:
    """Map focus planets / day lord into Dream Number 1–5."""
    candidates: list[int] = []
    for planet in judgment.get("focus_planets") or []:
        d = PLANET_DIGITS.get(planet)
        if d is None:
            continue
        # fold into 1–5
        n = ((d - 1) % 5) + 1
        candidates.append(n)
    day_n = ((sky.day_number - 1) % 5) + 1
    candidates.append(day_n)
    # Ketu/Moola native favour 2 (7→2) and Jupiter 3
    candidates.extend([2, 3])
    # weighted pick toward first focus hits
    return secrets.choice(candidates)


def pick_mains(pool: list[int], rng: random.Random) -> list[int]:
    avail = [n for n in pool if 1 <= n <= MAIN_MAX]
    if len(avail) < MAIN_PICK:
        # top up from 1–40 not already in pool (still rare)
        extra = [n for n in range(1, MAIN_MAX + 1) if n not in avail]
        rng.shuffle(extra)
        avail = avail + extra[: MAIN_PICK - len(avail)]
    return sorted(rng.sample(avail, MAIN_PICK))


def build_eurodreams_line(
    play_when: date | None = None,
    place: str = "ireland",
    seed: int | None = None,
) -> dict:
    when = play_when or date.today()
    profile = resolve_horoscope_profile(
        "sagittarius-moola", when, live=True, place=place
    )
    assert profile is not None
    mains_pool, _stars = horoscope_draw_pools(profile)
    sky = compute_sky(when, place_name=place)
    judgment = profile.get("judgment") or judge_for_moola_sagittarius(sky, natal=NATAL)
    rng = random.Random(seed) if seed is not None else random.SystemRandom()

    # Prefer birth∩today (≤40), then full score pool
    overlap = [n for n in (profile.get("overlap_mains") or []) if 1 <= n <= MAIN_MAX]
    score_pool = [n for n in (profile.get("score_mains") or mains_pool) if 1 <= n <= MAIN_MAX]
    primary = overlap if len(overlap) >= MAIN_PICK else score_pool
    mains = pick_mains(primary, rng)
    dream = dream_from_sky(sky, judgment)

    return {
        "game": "EuroDreams",
        "play_date": when.isoformat(),
        "main_numbers": mains,
        "dream_number": dream,
        "sum": sum(mains),
        "horoscope": {
            "label": profile.get("label"),
            "judgment": judgment,
            "overlap_mains_le40": overlap,
            "pool_mains_le40": sorted(set(score_pool)),
        },
        "natal": NATAL.get("label"),
        "disclaimer": (
            "Horoscope-shaped Quick Pick only. EuroDreams top prize odds ~1 in 19.2M. "
            "Play responsibly."
        ),
    }


def print_ticket(out: dict) -> None:
    m = ", ".join(f"{n:02d}" for n in out["main_numbers"])
    print()
    print("=" * 56)
    print("  EURODREAMS — TODAY'S LINE")
    print("=" * 56)
    print(f"  Play date: {out['play_date']}")
    print(f"  Main:      {m}")
    print(f"  Dream:     {out['dream_number']:02d}")
    print(f"  Sum:       {out['sum']}")
    j = (out.get("horoscope") or {}).get("judgment") or {}
    if j:
        print(f"  Sky:       {j.get('tone')} (score {j.get('score')})")
    print("=" * 56)
    print("  Ireland: €2.50 / line — sales close 19:30 on draw nights.")
    print("  Odds unchanged — play only what you can afford.")
    print()


def main() -> None:
    p = argparse.ArgumentParser(description="EuroDreams line from Dhanu/Moola + live sky")
    p.add_argument("--play-date", default=None, help="YYYY-MM-DD (default today)")
    p.add_argument("--horoscope-place", default="ireland")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Optional JSON path",
    )
    args = p.parse_args()
    when = parse_play_date(args.play_date) or date.today()
    out = build_eurodreams_line(when, place=args.horoscope_place, seed=args.seed)
    print_ticket(out)
    h = out.get("horoscope") or {}
    print("--- HOROSCOPE ---")
    print(f"  {h.get('label')}")
    j = h.get("judgment") or {}
    for note in (j.get("notes") or [])[:5]:
        print(f"  • {note}")
    om = ", ".join(f"{n:02d}" for n in h.get("overlap_mains_le40") or [])
    print(f"  Birth∩today (≤40): [{om}]")
    print()
    if args.output:
        import json

        args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        print(f"Saved: {args.output}")


if __name__ == "__main__":
    main()
