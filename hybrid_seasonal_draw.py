#!/usr/bin/env python3
"""
Seasonal fusion draw: hybrid_draw + seasonal_analysis.json bias.

Same random pool and filters as hybrid_draw, but adds a soft seasonal score
from analyze_seasonal.py (month / half-month profiles + surviving patterns).

Defaults favour variety: flat stars + random pick from top lines.

  python3 hybrid_seasonal_draw.py --morning --pool 50000
  python3 hybrid_seasonal_draw.py --refresh-seasonal --pool 50000
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from datetime import date
from pathlib import Path

from generate_predictions import (
    analyze_sorted_positions,
    build_consensus_line,
    common_deltas,
    compute_sum_band,
    line_meets_long_due,
    load_draws,
    long_due_mains_on_line,
    lookback_label,
    position_limits_from_draws,
    print_consensus_line,
    score_dead_random_shape,
    score_long_due_soft,
    select_diverse_lines,
    select_sum_stratified_lines,
    shape_rule_sets,
    window_draws,
)
from generate_predictions import draws_since_last_seen
from hybrid_draw import (
    apply_flat_stars,
    fusion_candidate_as_ticket,
    parse_exclude_stars,
    print_compact_ticket,
    print_morning_explanation,
    print_morning_ticket,
    print_play_line,
    random_valid_ticket,
    resolve_play_ticket,
)
from horoscope_align import (
    get_profile,
    horoscope_draw_pools,
    line_meets_horoscope,
    list_profiles,
    resolve_family_best_profile,
    resolve_horoscope_profile,
    score_horoscope_fit,
)
from vedic_transit import list_places
from prediction_engine import rank_numbers_enhanced, score_line_enhanced
from seasonal_scoring import (
    build_seasonal_context,
    load_seasonal_analysis,
    parse_play_date,
    play_calendar,
    score_seasonal_fit,
)


def ensure_seasonal_analysis(path: Path, refresh: bool, quiet: bool = False) -> None:
    if path.exists() and not refresh:
        return
    lot_dir = Path(__file__).parent
    venv_py = lot_dir / ".venv" / "bin" / "python"
    py = str(venv_py) if venv_py.exists() else sys.executable
    script = lot_dir / "analyze_seasonal.py"
    if not script.exists():
        raise SystemExit("analyze_seasonal.py not found")
    if not quiet:
        print("Building seasonal analysis (analyze_seasonal.py)...")
    cmd = [py, str(script), "-o", str(path)]
    if quiet:
        cmd.append("--quiet")
    subprocess.run(cmd, cwd=lot_dir, check=True)


def build_seasonal_fusion_pool(
    draws: list[dict],
    pool_size: int,
    lookback: int,
    decay: float,
    seasonal_ctx: dict,
    seasonal_weight: float,
    position_filter: bool = True,
    position_band: float = 70,
    flat_stars: bool = True,
    exclude_stars: set[int] | None = None,
    long_due_gap: int = 0,
    long_due_min: int = 0,
    horoscope_profile: dict | None = None,
    horoscope_min_mains: int = 2,
    horoscope_min_stars: int = 1,
    horoscope_weight: float = 1.0,
    horoscope_hard: bool = True,
    horoscope_only: bool = False,
    loose_shape: bool = False,
    wild_shape: bool = False,
    soft_long_due: bool = False,
    long_due_soft_weight: float = 1.0,
    dead_random_weight: float = 1.0,
) -> tuple[list[tuple[float, list[int], list[int], dict]], dict, int, dict | None, dict[int, int]]:
    attempts = 0
    # wild implies the widest shape gates
    use_loose = loose_shape or wild_shape
    fixed_band, odd_counts, low_counts = shape_rule_sets(loose=use_loose, wild=wild_shape)
    sum_band = fixed_band if fixed_band is not None else compute_sum_band(draws)[:2]
    position_limits = (
        position_limits_from_draws(draws, band_pct=position_band) if position_filter else None
    )
    main_gaps, _ = draws_since_last_seen(draws)
    ctx = rank_numbers_enhanced(draws, lookback, decay)
    if flat_stars:
        apply_flat_stars(ctx)
    recent = window_draws(draws, lookback)
    top_deltas = common_deltas(recent)

    horo_main_pool: list[int] | None = None
    horo_star_pool: list[int] | None = None
    if horoscope_only and horoscope_profile:
        horo_main_pool, horo_star_pool = horoscope_draw_pools(horoscope_profile)
        if len(horo_main_pool) < 5 or len(horo_star_pool) < 2:
            raise SystemExit(
                f"--horoscope-only needs ≥5 mains and ≥2 stars in profile; "
                f"got {len(horo_main_pool)} mains, {len(horo_star_pool)} stars"
            )

    candidates: list[tuple[float, list[int], list[int], dict]] = []
    seen: set[tuple[int, ...]] = set()
    if position_limits:
        tail = (100 - position_band) / 2
        attempt_mult = 30 + int(tail * 1.4)
    else:
        attempt_mult = 25
    if use_loose:
        attempt_mult = max(12, attempt_mult - 8)
    if wild_shape:
        attempt_mult = max(8, attempt_mult - 4)  # almost all shapes legal
    if long_due_min > 0:
        attempt_mult += 20 + long_due_min * 8
    if horoscope_profile and horoscope_hard and not horoscope_only:
        attempt_mult += 25 + horoscope_min_mains * 10 + horoscope_min_stars * 8
    if horoscope_only:
        attempt_mult = max(attempt_mult, 40)  # smaller pools → more shape rejects
    max_attempts = pool_size * attempt_mult
    soft_gap = long_due_gap if long_due_gap > 0 else 15

    while len(candidates) < pool_size and attempts < max_attempts:
        attempts += 1
        ticket = random_valid_ticket(
            sum_band,
            ctx["main_tiers"],
            position_limits,
            exclude_stars,
            main_gaps=main_gaps,
            long_due_gap=long_due_gap,
            long_due_min=long_due_min,
            odd_counts=odd_counts,
            low_counts=low_counts,
            # Tight mode keeps ≥1 cold; loose/wild treat cold via scoring only
            require_cold=not use_loose,
            main_pool=horo_main_pool,
            star_pool=horo_star_pool,
        )
        if ticket is None:
            continue
        main, stars = ticket
        if (
            horoscope_profile
            and horoscope_hard
            and not horoscope_only
            and not line_meets_horoscope(
                main,
                stars,
                horoscope_profile,
                min_mains=horoscope_min_mains,
                min_stars=horoscope_min_stars,
            )
        ):
            continue
        key = tuple(main + stars)
        if key in seen:
            continue
        seen.add(key)
        base, breakdown = score_line_enhanced(main, stars, ctx, sum_band, top_deltas)
        if horoscope_only:
            breakdown["horoscope_only"] = True
        # Loose/wild: mid-sum "center" bonus was why every play ticket sat ~125
        if use_loose:
            mid_bias = float(breakdown.get("sum_center") or 0)
            base -= mid_bias
            breakdown["sum_center"] = 0.0
            breakdown["sum_center_neutralized"] = round(mid_bias, 2)
        seasonal_pts, s_break = score_seasonal_fit(main, stars, seasonal_ctx, seasonal_weight)
        if use_loose and s_break:
            # Drop seasonal sum-to-month-mean pull (also pins tickets near ~127)
            pull = float(s_break.get("seasonal_sum") or 0)
            seasonal_pts = round(max(0.0, seasonal_pts - pull), 2)
            s_break = dict(s_break)
            s_break["seasonal_sum"] = 0.0
            s_break["seasonal_sum_neutralized"] = round(pull, 2)
            s_break["seasonal_total"] = seasonal_pts
        breakdown["seasonal"] = s_break
        horo_pts = 0.0
        if horoscope_profile:
            score_profile = horoscope_profile
            if wild_shape:
                # Soft flavour only: birth∩today (or core), not the huge live∪birth merge
                # that made every mid ticket look "fully aligned".
                score_profile = dict(horoscope_profile)
                om = list(
                    horoscope_profile.get("overlap_mains")
                    or horoscope_profile.get("core_mains")
                    or horoscope_profile.get("mains")
                    or []
                )
                os_ = list(
                    horoscope_profile.get("overlap_stars")
                    or horoscope_profile.get("stars")
                    or []
                )
                if len(om) >= 3:
                    score_profile["score_mains"] = om
                    score_profile["mains"] = om
                if len(os_) >= 1:
                    score_profile["score_stars"] = os_
                    score_profile["stars"] = os_
            horo_pts, h_break = score_horoscope_fit(
                main,
                stars,
                score_profile,
                main_gaps=main_gaps,
                main_tiers=ctx["main_tiers"],
                long_due_gap=soft_gap,
                weight=horoscope_weight,
            )
            if wild_shape:
                # Cap so dead-random extremes can beat "safe" horoscope stacks
                horo_pts = min(horo_pts, 14.0)
                h_break = dict(h_break)
                h_break["horoscope_total"] = horo_pts
                h_break["wild_capped"] = True
            breakdown["horoscope"] = h_break
        ld_soft_pts = 0.0
        if soft_long_due:
            ld_soft_pts, ld_hits = score_long_due_soft(
                main, main_gaps, gap_threshold=soft_gap, weight=long_due_soft_weight
            )
            breakdown["long_due_soft"] = {
                "points": ld_soft_pts,
                "hits": ld_hits,
                "gap_threshold": soft_gap,
            }
        dead_pts = 0.0
        if wild_shape:
            dead_pts, d_break = score_dead_random_shape(
                main, stars, weight=dead_random_weight
            )
            breakdown["dead_random"] = d_break
        breakdown["origin"] = "fair_random_simulation"
        breakdown["long_due_mains"] = long_due_mains_on_line(main, main_gaps, soft_gap)
        breakdown["loose_shape"] = use_loose
        breakdown["wild_shape"] = wild_shape
        total = base + seasonal_pts + horo_pts + ld_soft_pts + dead_pts
        breakdown["total"] = round(total, 2)
        candidates.append((total, main, stars, breakdown))

    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates, ctx, attempts, position_limits, main_gaps


def print_seasonal_banner(seasonal_ctx: dict, weight: float, analysis_path: Path) -> None:
    print("--- SEASONAL CONTEXT ---")
    print(f"  Analysis file: {analysis_path.name}")
    print(
        f"  Play window:   {seasonal_ctx['month_name']} "
        f"(month {seasonal_ctx['month']})  half={seasonal_ctx['half']}"
    )
    p = seasonal_ctx.get("profile") or {}
    if p:
        print(
            f"  Month profile: mean sum {p.get('mean_sum', '?')}, "
            f"2-low rate {p.get('pct_2low', 0):.0%}, "
            f"first ball single-digit {p.get('pct_first_single', 0):.0%}"
        )
    print(
        f"  BH survivors for this window: {len(seasonal_ctx.get('survivors', []))} "
        f"(of {seasonal_ctx.get('survivors_bh_total', '?')} total in file)"
    )
    hints = seasonal_ctx.get("star_hints") or []
    if hints:
        stars = ", ".join(f"{h['star']:02d}" for h in hints)
        print(f"  Star hints (month deviation): {stars}")
    print(f"  Seasonal weight: {weight} (added to fusion score; soft bias only)\n")


def print_seasonal_fusion_report(out: dict) -> None:
    print("=" * 68)
    print("SEASONAL FUSION — random pool + history rank + month/half bias")
    print("=" * 68)
    print(f"\n{out['disclaimer']}\n")
    meta = out["fusion_meta"]
    sc = out.get("seasonal_context", {})
    print(f"Draws in history:     {out['draws_analyzed']}")
    print(f"Play date window:     {out.get('play_date', '?')}  ({sc.get('month_name')} {sc.get('half')})")
    print(f"Random pool size:     {meta['pool_generated']:,} fair tickets")
    print(f"Pool attempts:        {meta['pool_attempts']:,}")
    print(
        f"Frequency window:     {lookback_label(meta['lookback'], out['draws_analyzed'])}  |  "
        f"decay: {meta['decay']}  |  seasonal weight: {meta.get('seasonal_weight', 1.0)}"
    )
    print(f"Seed:                 {meta['seed']}")
    if meta.get("flat_stars"):
        print("Stars:                flat scores (history-neutral)")
    if meta.get("exclude_stars"):
        print(f"Excluded stars:       {meta['exclude_stars']}")

    print("\n--- How this differs ---")
    for line in out["unique_approach"]:
        print(f"  • {line}")

    tiers = {**out.get("main_tiers", {}), **out.get("star_tiers", {})}
    play = out.get("play_line")
    src = out.get("ticket_from", "random")
    if play:
        print_play_line(play, tiers, src)
    if src != "consensus" and out.get("consensus_line"):
        print("\n--- CONSENSUS (vote across top lines; not used as play line) ---")
        print_consensus_line(out["consensus_line"], tiers)

    print("\n--- TOP FUSION LINES (random-born, history + seasonal rank) ---")
    for line in out["fusion_lines"]:
        m = ", ".join(f"{n:02d}" for n in line["main_numbers"])
        s = ", ".join(f"{n:02d}" for n in line["lucky_stars"])
        seasonal = line.get("breakdown", {}).get("seasonal", {}).get("seasonal_total", 0)
        print(
            f"\n  #{line['rank']}  fusion={line['score']:.1f}  seasonal+{seasonal:.1f}  "
            f"sum={line['sum']}  tiers={line.get('breakdown', {}).get('tiers', {})}"
        )
        print(f"      Main:  {m}")
        print(f"      Stars: {s}")

    print("\n" + "=" * 68)


def _seasonal_breakdown_for_play(out: dict) -> dict | None:
    play = out.get("play_line") or {}
    pm = tuple(play.get("main_numbers") or [])
    ps = tuple(play.get("lucky_stars") or [])
    if not pm:
        return None
    for line in out.get("fusion_lines", []):
        if tuple(line.get("main_numbers") or []) == pm and tuple(line.get("lucky_stars") or []) == ps:
            return line.get("breakdown", {}).get("seasonal")
    return None


def print_seasonal_explanation_extra(out: dict) -> None:
    play = out.get("play_line") or {}
    meta = out.get("fusion_meta", {})
    sc = out.get("seasonal_context", {})
    print("--- SEASONAL FIT (this ticket) ---")
    print(
        f"  Window: {sc.get('month_name')} {sc.get('half')}  |  "
        f"weight={meta.get('seasonal_weight', 1.0)}"
    )
    b = _seasonal_breakdown_for_play(out)
    if not b and out.get("fusion_lines"):
        b = out["fusion_lines"][0].get("breakdown", {}).get("seasonal", {})
    if b:
        print(f"  Seasonal bonus: {b.get('seasonal_total', 0)}")
        for k, v in b.items():
            if k != "seasonal_total":
                print(f"    {k}: {v}")
    print()


# --ticket-from balanced
BALANCED_SUM_WINDOW = 4  # play a line whose sum is within ±4 of a real past draw's sum
BALANCED_TOP_N = 25  # random among this many best-scored lines in the window
CROWD_MAX_MAIN = 31  # lines with every main ≤31 are popular "birthday" picks


def pick_balanced_ticket(
    fusion_candidates: list[tuple[float, list[int], list[int], dict]],
    draws: list[dict],
    seed: int | None,
) -> dict | None:
    """
    Copy the sum of a randomly chosen past draw, then play one of the
    best-scored lines near that sum. Played lines therefore spread over sums
    the way real draws do, instead of "top" always playing a very low sum —
    so ordinary and high lines (e.g. 13-26-35-36-37) get played too.
    Skips all-≤31 lines (popular picks mean a shared jackpot).
    """
    if not fusion_candidates or not draws:
        return None
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    target = sum(rng.choice(draws)["numbers"])
    ranked = [
        (rank, c)
        for rank, c in enumerate(fusion_candidates, 1)
        if max(c[1]) > CROWD_MAX_MAIN
    ]
    near = [rc for rc in ranked if abs(sum(rc[1][1]) - target) <= BALANCED_SUM_WINDOW]
    choices = (near or ranked)[:BALANCED_TOP_N]
    if not choices:
        return None
    rank, (score, main, stars, breakdown) = rng.choice(choices)
    ticket = fusion_candidate_as_ticket(
        score, main, stars, breakdown, "balanced", rank, len(fusion_candidates)
    )
    ticket["breakdown"] = breakdown
    ticket["balanced_target_sum"] = target
    return ticket


def build_seasonal_output(
    draws: list[dict],
    seasonal_analysis: dict,
    play_when: date,
    analysis_path: Path,
    pool_size: int = 20000,
    lookback: int = 0,
    decay: float = 0.97,
    top_n: int = 10,
    seed: int | None = None,
    position_filter: bool = True,
    position_band: float = 70,
    ticket_from: str = "long-due",
    random_from: int = 10,
    flat_stars: bool = True,
    exclude_stars: set[int] | None = None,
    seasonal_weight: float = 1.0,
    long_due_gap: int = 15,
    long_due_min: int = 2,
    horoscope_name: str | None = None,
    horoscope_min_mains: int = 2,
    horoscope_min_stars: int = 1,
    horoscope_weight: float = 1.0,
    horoscope_live: bool = True,
    horoscope_place: str = "ireland",
    horoscope_hard: bool = True,
    horoscope_only: bool = False,
    loose_shape: bool = False,
    wild_shape: bool = False,
    soft_long_due: bool = False,
    dead_random_weight: float = 1.0,
    include_enhanced_reference: bool = False,
) -> dict:
    month, half, _ = play_calendar(play_when)
    seasonal_ctx = build_seasonal_context(seasonal_analysis, month, half)
    horoscope_profile = resolve_horoscope_profile(
        horoscope_name,
        play_when,
        live=horoscope_live,
        place=horoscope_place,
    )

    use_loose = loose_shape or wild_shape
    # Hard long-due gate only when picking from a long-due-filtered pool
    hard_long_due = ticket_from == "long-due" and not soft_long_due
    fusion_candidates, ctx, pool_attempts, position_limits, main_gaps = build_seasonal_fusion_pool(
        draws,
        pool_size,
        lookback,
        decay,
        seasonal_ctx,
        seasonal_weight,
        position_filter=position_filter,
        position_band=position_band,
        flat_stars=flat_stars,
        exclude_stars=exclude_stars,
        long_due_gap=long_due_gap if hard_long_due else (long_due_gap if soft_long_due else 0),
        long_due_min=long_due_min if hard_long_due else 0,
        horoscope_profile=horoscope_profile,
        horoscope_min_mains=horoscope_min_mains,
        horoscope_min_stars=horoscope_min_stars,
        horoscope_weight=horoscope_weight,
        horoscope_hard=horoscope_hard and horoscope_profile is not None,
        horoscope_only=horoscope_only and horoscope_profile is not None,
        loose_shape=use_loose,
        wild_shape=wild_shape,
        soft_long_due=soft_long_due,
        dead_random_weight=dead_random_weight,
    )
    # Loose/wild: mix sum bands so extreme wins can be played
    if wild_shape:
        fusion_lines = select_sum_stratified_lines(
            fusion_candidates,
            top_n,
            bands=((65, 100), (100, 140), (140, 180), (180, 220)),
            max_per_star_pair=1,
            max_per_main=2,
        )
    elif use_loose:
        fusion_lines = select_sum_stratified_lines(
            fusion_candidates,
            top_n,
            bands=((75, 110), (110, 150), (150, 185)),
            max_per_star_pair=1,
            max_per_main=3,
        )
    else:
        fusion_lines = select_diverse_lines(
            fusion_candidates,
            top_n,
            max_per_star_pair=2,
            max_per_main=None,
        )

    fixed_band, _, _ = shape_rule_sets(loose=use_loose, wild=wild_shape)
    sum_lo, sum_hi = (fixed_band if fixed_band is not None else compute_sum_band(draws)[:2])
    consensus = build_consensus_line(
        fusion_lines,
        ctx["main_tiers"],
        ctx["star_tiers"],
        (sum_lo, sum_hi),
        position_limits=position_limits,
    )
    # Soft long-due + ticket-from long-due → random from full scored pool (bonus already applied)
    pick_from_pool = ticket_from in ("pool", "long-due")
    play_line = (
        pick_balanced_ticket(fusion_candidates, draws, seed)
        if ticket_from == "balanced"
        else None
    ) or resolve_play_ticket(
        fusion_lines,
        consensus,
        "pool" if (ticket_from == "long-due" and soft_long_due) else ticket_from,
        random_from,
        seed,
        fusion_candidates=fusion_candidates if pick_from_pool else None,
        main_gaps=main_gaps,
        long_due_gap=long_due_gap if hard_long_due else 0,
    )
    if play_line and horoscope_profile:
        horo = (play_line.get("breakdown") or {}).get("horoscope")
        if not horo:
            _, horo = score_horoscope_fit(
                play_line["main_numbers"],
                play_line["lucky_stars"],
                horoscope_profile,
                main_gaps=main_gaps,
                main_tiers=ctx["main_tiers"],
                long_due_gap=long_due_gap if (hard_long_due or soft_long_due) else 15,
                weight=horoscope_weight,
            )
        play_line["horoscope"] = horo
    position_ranges = (
        analyze_sorted_positions(draws, band_pct=position_band) if position_filter else None
    )

    horo_filter = ""
    if horoscope_profile:
        if horoscope_only:
            horo_filter = f", horoscope-only balls ({horoscope_name})"
        elif horoscope_hard:
            horo_filter = (
                f", hard horoscope {horoscope_name} "
                f"(≥{horoscope_min_mains} mains, ≥{horoscope_min_stars} stars)"
            )
        else:
            horo_filter = f", soft horoscope {horoscope_name} (score bonus only)"
    if wild_shape:
        shape_note = (
            f", WILD dead-random shape sum {sum_lo}-{sum_hi} odd/low 0-5 "
            f"(astrology soft + unguessable bias)"
        )
    elif use_loose:
        shape_note = f", loose shape sum {sum_lo}-{sum_hi} odd/low 1-4"
    else:
        shape_note = ""
    ld_note = ""
    if hard_long_due:
        ld_note = f", ≥{long_due_min} long-due mains (≥{long_due_gap} draws absent)"
    elif soft_long_due:
        ld_note = f", soft long-due bonus (gap≥{long_due_gap})"

    return {
        "mode": "seasonal_fusion",
        "ticket_from": ticket_from,
        "random_from": random_from,
        "play_line": play_line,
        "play_date": play_when.isoformat(),
        "seasonal_context": seasonal_ctx,
        "seasonal_analysis_file": str(analysis_path),
        "horoscope": {
            "profile": horoscope_name,
            "label": horoscope_profile.get("label") if horoscope_profile else None,
            "live": bool(horoscope_profile.get("live")) if horoscope_profile else False,
            "place": horoscope_place if horoscope_profile else None,
            "mains": list(horoscope_profile["mains"]) if horoscope_profile else [],
            "stars": list(horoscope_profile["stars"]) if horoscope_profile else [],
            "live_mains": list(horoscope_profile.get("live_mains") or [])
            if horoscope_profile
            else [],
            "live_stars": list(horoscope_profile.get("live_stars") or [])
            if horoscope_profile
            else [],
            "overlap_mains": list(horoscope_profile.get("overlap_mains") or [])
            if horoscope_profile
            else [],
            "overlap_stars": list(horoscope_profile.get("overlap_stars") or [])
            if horoscope_profile
            else [],
            "transit": horoscope_profile.get("transit") if horoscope_profile else None,
            "judgment": horoscope_profile.get("judgment") if horoscope_profile else None,
            "min_mains": horoscope_min_mains if horoscope_profile else None,
            "min_stars": horoscope_min_stars if horoscope_profile else None,
            "weight": horoscope_weight if horoscope_profile else None,
            "hard_filter": horoscope_hard if horoscope_profile else None,
            "horoscope_only": horoscope_only if horoscope_profile else None,
            "draw_mains": list(horoscope_draw_pools(horoscope_profile)[0])
            if (horoscope_only and horoscope_profile)
            else [],
            "draw_stars": list(horoscope_draw_pools(horoscope_profile)[1])
            if (horoscope_only and horoscope_profile)
            else [],
        },
        "loose_shape": use_loose,
        "wild_shape": wild_shape,
        "soft_long_due": soft_long_due,
        "position_filter": position_filter,
        "position_band": position_band,
        "position_limits": position_limits,
        "sorted_position_ranges": position_ranges,
        "sum_band": {"min": sum_lo, "max": sum_hi},
        "disclaimer": (
            "Seasonal fusion adds a soft month/half bias from seasonal_analysis.json. "
            "Horoscope alignment is traditional preference only. "
            "Draws remain random; this does not improve jackpot odds."
        ),
        "draws_analyzed": len(draws),
        "fusion_meta": {
            "pool_generated": len(fusion_candidates),
            "pool_attempts": pool_attempts,
            "pool_target": pool_size,
            "lookback": lookback,
            "decay": decay,
            "seed": seed,
            "flat_stars": flat_stars,
            "exclude_stars": sorted(exclude_stars) if exclude_stars else [],
            "seasonal_weight": seasonal_weight,
            "seasonal_month": month,
            "seasonal_half": half,
            "long_due_gap": long_due_gap if (hard_long_due or soft_long_due) else None,
            "long_due_min": long_due_min if hard_long_due else None,
            "soft_long_due": soft_long_due,
            "loose_shape": use_loose,
            "wild_shape": wild_shape,
            "dead_random_weight": dead_random_weight if wild_shape else None,
            "horoscope": horoscope_name,
            "horoscope_hard": horoscope_hard if horoscope_profile else None,
            "horoscope_only": horoscope_only if horoscope_profile else None,
            "horoscope_live": horoscope_live if horoscope_profile else None,
            "horoscope_place": horoscope_place if horoscope_profile else None,
            "horoscope_weight": horoscope_weight if horoscope_profile else None,
        },
        "unique_approach": [
            "Random: fair mechanical draw (secrets)",
            (
                f"Filter: sum, parity, high/low, cold"
                + shape_note
                + (
                    f", position bands (~{position_band:.0f}%)"
                    if position_filter
                    else " (no position bands)"
                )
                + ld_note
                + horo_filter
            ),
            (
                "Rank: enhanced history + seasonal + soft long-due/horoscope bonuses "
                "(reference only; does not change odds)"
                if (horoscope_profile or soft_long_due)
                else "Rank: enhanced history score + seasonal month/half bonus (reference only)"
            ),
            "Stars: flat scoring by default (more variety)",
            (
                f"Pick: dead random from {pool_size:,} valid tickets with long-due mains"
                if hard_long_due
                else (
                    f"Pick: uniform random from all {pool_size:,} valid pool tickets (score-neutral)"
                    if ticket_from in ("pool", "long-due") and soft_long_due
                    else (
                        f"Pick: uniform random from all {pool_size:,} valid pool tickets (score-neutral)"
                        if ticket_from == "pool"
                        else f"Pick: {ticket_from} from top {random_from} ranked lines"
                    )
                )
            ),
        ],
        "fusion_lines": fusion_lines,
        "top_suggested_lines": fusion_lines,
        "consensus_line": consensus,
        "top_15_main_numbers_by_score": ctx["main"][:15],
        "top_lucky_stars_by_score": ctx["stars"][:6],
        "all_main_ranked": ctx["main"],
        "all_stars_ranked": ctx["stars"],
        "main_tiers": ctx["main_tiers"],
        "star_tiers": ctx["star_tiers"],
    }


def print_family_edge_banner(edge: dict) -> None:
    print("--- FAMILY EDGE TODAY ---")
    moon = edge.get("moon_nakshatra") or {}
    print(
        f"  Sky:  {edge.get('when_local')}  {edge.get('place')}  |  "
        f"Moon {moon.get('name')} / {edge.get('moon_rashi')}  |  "
        f"day {edge.get('day_lord')}"
    )
    winner = edge.get("winner_detail") or {}
    print(
        f"  Best: {winner.get('person')} — {winner.get('rashi')}/{winner.get('nakshatra')}  "
        f"({winner.get('tone')}, score {winner.get('score')})"
    )
    for row in edge.get("ranking") or []:
        mark = "◀" if row.get("person") == edge.get("winner") else " "
        print(
            f"  {mark} {row['person']:9}  {row.get('rashi')}/{row.get('nakshatra'):16}  "
            f"score {row.get('score'):+d}  {row.get('tone')}"
        )
    print()


def apply_family_best(args: argparse.Namespace, play_when: date) -> dict | None:
    """If --family-best, pick the person with strongest natal edge and set --horoscope."""
    if not getattr(args, "family_best", False):
        return None
    winner, _profile, edge = resolve_family_best_profile(
        play_when,
        live=not args.no_live_horoscope,
        place=args.horoscope_place,
    )
    args.horoscope = winner
    # Wild = soft astrology + dead-random shapes (do NOT lock every ball to pools)
    if getattr(args, "wild", False) or getattr(args, "wild_shape", False):
        args.horoscope_only = False
        args.soft_horoscope = True
        return edge
    if not getattr(args, "horoscope_only", False) and "--horoscope-only" not in sys.argv:
        # Default family-best runs prefer their pools
        args.horoscope_only = True
    return edge


def run_morning(args: argparse.Namespace) -> None:
    lot_dir = Path(__file__).parent
    quiet = args.quiet or not args.verbose
    update_cmd = [sys.executable, str(lot_dir / "update_results.py")]
    if quiet:
        update_cmd.append("--quiet")
    if not quiet:
        print("Updating latest results...")
    subprocess.run(update_cmd, cwd=lot_dir, check=True)
    ensure_seasonal_analysis(args.seasonal_file, args.refresh_seasonal, quiet=quiet)
    analysis = load_seasonal_analysis(args.seasonal_file)
    draws = load_draws(args.input)
    play_when = parse_play_date(args.play_date) or date.today()
    family_edge = apply_family_best(args, play_when)
    if args.horoscope:
        args.horoscope_hard = bool(
            args.hard_horoscope
            or (
                not args.soft_horoscope
                and not args.loose_shape
                and not args.wild
                and not args.horoscope_only
            )
        )
        if args.horoscope_only or args.soft_horoscope or args.wild:
            args.horoscope_hard = False

    out = build_seasonal_output(
        draws,
        analysis,
        play_when,
        args.seasonal_file,
        pool_size=args.pool,
        lookback=args.lookback,
        decay=args.decay,
        top_n=args.lines,
        seed=args.seed,
        position_filter=not args.no_position_filter,
        position_band=args.position_band,
        ticket_from=args.ticket_from,
        random_from=args.random_from,
        flat_stars=not args.no_flat_stars,
        exclude_stars=parse_exclude_stars(args.exclude_stars),
        seasonal_weight=args.seasonal_weight,
        long_due_gap=args.long_due_gap,
        long_due_min=args.long_due_min,
        horoscope_name=args.horoscope,
        horoscope_min_mains=args.horoscope_min_mains,
        horoscope_min_stars=args.horoscope_min_stars,
        horoscope_weight=args.horoscope_weight,
        horoscope_live=not args.no_live_horoscope,
        horoscope_place=args.horoscope_place,
        horoscope_hard=args.horoscope_hard,
        horoscope_only=args.horoscope_only,
        loose_shape=args.loose_shape,
        wild_shape=args.wild,
        soft_long_due=args.soft_long_due,
        dead_random_weight=getattr(args, "dead_random_weight", 1.15),
    )
    if family_edge:
        out["family_edge"] = family_edge
    if quiet:
        if family_edge and family_edge.get("winner"):
            w = family_edge.get("winner_detail") or {}
            print(
                f"Edge:   {family_edge['winner']} "
                f"({w.get('rashi')}/{w.get('nakshatra')}, "
                f"{w.get('tone')} {w.get('score'):+d})"
            )
        if out.get("wild_shape"):
            print("Mode:   wild (astrology soft + dead-random shapes)")
        print_compact_ticket(out.get("play_line"))
        pl = out.get("play_line") or {}
        if pl.get("balanced_target_sum"):
            print(f"Target: sum near {pl['balanced_target_sum']} (copied from a past draw)")
        dead = (pl.get("breakdown") or {}).get("dead_random") or {}
        if dead.get("reasons"):
            print(f"Weird:  {', '.join(dead['reasons'])}")
        horo = (pl.get("breakdown") or {}).get("horoscope") or {}
        if horo.get("aligned_mains") is not None:
            am = ", ".join(f"{n:02d}" for n in horo.get("aligned_mains") or [])
            ash = ", ".join(f"{n:02d}" for n in horo.get("aligned_stars") or [])
            print(f"Astro:  mains [{am}]  stars [{ash}]")
    else:
        if family_edge:
            print_family_edge_banner(family_edge)
        print_seasonal_banner(out["seasonal_context"], args.seasonal_weight, args.seasonal_file)
        if out.get("loose_shape") or out.get("soft_long_due") or out.get("wild_shape"):
            horo_mode = "only" if (out.get("horoscope") or {}).get("horoscope_only") else (
                "hard" if (out.get("horoscope") or {}).get("hard_filter") else "soft/off"
            )
            shape_lbl = "wild" if out.get("wild_shape") else (
                "loose" if out.get("loose_shape") else "strict"
            )
            print(
                f"--- {'WILD' if out.get('wild_shape') else 'LOOSE'} MODE ---  "
                f"shape={shape_lbl}  "
                f"long-due={'soft' if out.get('soft_long_due') else 'hard/off'}  "
                f"horoscope={horo_mode}"
            )
            print()
        if out.get("horoscope", {}).get("profile"):
            print_horoscope_banner(out["horoscope"])
        latest = draws[0]["date"] if draws else "?"
        print_morning_ticket(out.get("play_line"), len(draws), latest)
    if args.explain and not quiet:
        print_morning_explanation(out)
        print_seasonal_explanation_extra(out)
    if not args.no_save:
        args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        if not quiet:
            print(f"Full details saved: {args.output}")


def print_horoscope_banner(horo: dict) -> None:
    print("--- HOROSCOPE ALIGN ---")
    print(f"  Profile: {horo.get('label') or horo.get('profile')}")
    live = horo.get("live")
    print(f"  Live sky: {'yes' if live else 'no (static birth numbers only)'}")
    if horo.get("horoscope_only"):
        print("  Mode:     HOROSCOPE-ONLY (every ball from profile pools)")
        dm = ", ".join(f"{n:02d}" for n in horo.get("draw_mains") or [])
        ds = ", ".join(f"{n:02d}" for n in horo.get("draw_stars") or [])
        print(f"  Draw mains: {dm}")
        print(f"  Draw stars: {ds}")
    if horo.get("place"):
        print(f"  Place:    {horo['place']}")
    transit = horo.get("transit") or {}
    if transit:
        nak = transit.get("moon_nakshatra") or {}
        print(
            f"  When:     {transit.get('when_local')}  "
            f"({transit.get('place')})"
        )
        print(
            f"  Moon:     {nak.get('name')} pada {nak.get('pada')} "
            f"(lord {nak.get('lord')}, # {nak.get('planet_number')})  "
            f"rashi { (transit.get('moon_rashi') or {}).get('name') }"
        )
        print(
            f"  Day lord: {transit.get('day_lord')} (#{transit.get('day_number')})  |  "
            f"Jupiter in {(transit.get('jupiter_rashi') or {}).get('name')}  |  "
            f"Ketu in {(transit.get('ketu_rashi') or {}).get('name')}"
        )
    judgment = horo.get("judgment") or {}
    if judgment:
        print(f"  Judgment: {judgment.get('tone')} (score {judgment.get('score')})")
        for note in (judgment.get("notes") or [])[:4]:
            print(f"    • {note}")
    mains = ", ".join(f"{n:02d}" for n in horo.get("mains") or [])
    stars = ", ".join(f"{n:02d}" for n in horo.get("stars") or [])
    print(f"  Filter mains: {mains}")
    print(f"  Filter stars: {stars}")
    if live:
        om = ", ".join(f"{n:02d}" for n in horo.get("overlap_mains") or [])
        os_ = ", ".join(f"{n:02d}" for n in horo.get("overlap_stars") or [])
        print(f"  Birth∩today mains: [{om}]  stars: [{os_}]")
    if not horo.get("horoscope_only"):
        print(
            f"  Require: ≥{horo.get('min_mains')} aligned mains, "
            f"≥{horo.get('min_stars')} aligned stars  |  weight={horo.get('weight')}"
        )
    print()


def main() -> None:
    lot_dir = Path(__file__).parent
    parser = argparse.ArgumentParser(
        description="Seasonal fusion: hybrid_draw + seasonal_analysis.json bias"
    )
    parser.add_argument("--morning", action="store_true", help="Update JSON + seasonal file, then run (quiet ticket only)")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="With --morning: show full report (default is ticket only)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Print ticket only (also default with --morning)",
    )
    parser.add_argument(
        "-i", "--input", type=Path, default=lot_dir / "euromillions_last_5_years.json"
    )
    parser.add_argument(
        "-o", "--output", type=Path, default=lot_dir / "seasonal_fusion_predictions.json"
    )
    parser.add_argument(
        "--seasonal-file",
        type=Path,
        default=lot_dir / "seasonal_analysis.json",
    )
    parser.add_argument(
        "--refresh-seasonal",
        action="store_true",
        help="Rebuild seasonal_analysis.json before running",
    )
    parser.add_argument("--pool", type=int, default=20000)
    parser.add_argument("--lookback", type=int, default=0)
    parser.add_argument("--decay", type=float, default=0.97)
    parser.add_argument("-n", "--lines", type=int, default=10)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--explain", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--no-position-filter", action="store_true")
    parser.add_argument("--position-band", type=float, default=70)
    parser.add_argument(
        "--ticket-from",
        choices=("consensus", "top", "random", "pool", "long-due", "balanced"),
        default="long-due",
        help=(
            "long-due=random among valid tickets with overdue mains (default); "
            "pool=any valid ticket; balanced=copy a past draw's sum, then random among "
            "the best lines near it (never all mains ≤31)"
        ),
    )
    parser.add_argument("--random-from", type=int, default=10)
    parser.add_argument(
        "--long-due-gap",
        type=int,
        default=15,
        help="Mains absent at least this many draws count as long-due (default 15)",
    )
    parser.add_argument(
        "--long-due-min",
        type=int,
        default=2,
        help="Require at least this many long-due mains per ticket (default 2)",
    )
    parser.add_argument(
        "--no-flat-stars",
        action="store_true",
        help="Use history-weighted star scores (default: flat stars for variety)",
    )
    parser.add_argument("--exclude-stars", default=None)
    parser.add_argument(
        "--seasonal-weight",
        type=float,
        default=1.0,
        help="Multiplier on seasonal bonus points (default 1.0)",
    )
    parser.add_argument(
        "--play-date",
        default=None,
        help="Simulate seasonal window for date YYYY-MM-DD (default: today)",
    )
    parser.add_argument(
        "--horoscope",
        default=None,
        metavar="PROFILE",
        help=(
            "Align tickets to traditional lucky numbers. "
            f"Profiles: {', '.join(list_profiles())}"
        ),
    )
    parser.add_argument(
        "--family-best",
        action="store_true",
        help=(
            "Score you/wife/son/daughter vs today's sky; use whoever has the "
            "strongest natal edge (sets --horoscope + --horoscope-only)"
        ),
    )
    parser.add_argument(
        "--horoscope-min-mains",
        type=int,
        default=2,
        help="Min aligned main numbers required when --horoscope is set (default 2)",
    )
    parser.add_argument(
        "--horoscope-min-stars",
        type=int,
        default=1,
        help="Min aligned lucky stars required when --horoscope is set (default 1)",
    )
    parser.add_argument(
        "--horoscope-weight",
        type=float,
        default=1.0,
        help="Multiplier on horoscope bonus (extra for aligned ∩ overdue/cold)",
    )
    parser.add_argument(
        "--no-live-horoscope",
        action="store_true",
        help="Use static birth lucky numbers only (skip today's Moon/planets)",
    )
    parser.add_argument(
        "--horoscope-place",
        default="ireland",
        help=f"Place for local sky time. Choices: {', '.join(list_places())} (default ireland)",
    )
    parser.add_argument(
        "--loose-shape",
        action="store_true",
        help=(
            "Widen sum (75–185) and allow 1–4 odd / 1–4 low so atypical wins stay in pool. "
            "Soft long-due/horoscope bonuses, diverse top lines, random pick from top band."
        ),
    )
    parser.add_argument(
        "--wild",
        action="store_true",
        help=(
            "Astrology + dead-random: allow all-low/all-high/extreme sums (65–220), "
            "soft horoscope bonus (not horoscope-only), reward unguessable shapes "
            "like 10-14-15-17-23. Implies loose shape + soft biases."
        ),
    )
    parser.add_argument(
        "--soft-long-due",
        action="store_true",
        help="Score-bonus for overdue mains instead of hard pool filter",
    )
    parser.add_argument(
        "--soft-horoscope",
        action="store_true",
        help="Horoscope as score bonus only (no hard min-hit filter)",
    )
    parser.add_argument(
        "--hard-horoscope",
        action="store_true",
        help="Require horoscope min mains/stars in the pool (overrides soft)",
    )
    parser.add_argument(
        "--horoscope-only",
        action="store_true",
        help="Draw every main and star only from horoscope pools (requires --horoscope)",
    )
    args = parser.parse_args()

    if not 0 < args.position_band <= 100:
        raise SystemExit("--position-band must be > 0 and <= 100")
    if args.long_due_gap < 1:
        raise SystemExit("--long-due-gap must be >= 1")
    if args.long_due_min < 1 or args.long_due_min > 5:
        raise SystemExit("--long-due-min must be between 1 and 5")
    if args.horoscope_min_mains < 0 or args.horoscope_min_mains > 5:
        raise SystemExit("--horoscope-min-mains must be between 0 and 5")
    if args.horoscope_min_stars < 0 or args.horoscope_min_stars > 2:
        raise SystemExit("--horoscope-min-stars must be between 0 and 2")
    if args.family_best and args.horoscope:
        raise SystemExit("Use only one of --family-best / --horoscope")
    if args.horoscope:
        get_profile(args.horoscope)  # validate early
    if args.soft_horoscope and args.hard_horoscope:
        raise SystemExit("Use only one of --soft-horoscope / --hard-horoscope")
    if args.horoscope_only and not args.horoscope and not args.family_best:
        raise SystemExit("--horoscope-only requires --horoscope PROFILE or --family-best")

    # Wild = dead-random shapes + soft astrology (overrides horoscope-only lock)
    if args.wild:
        args.loose_shape = True
        args.soft_horoscope = True
        args.horoscope_only = False
        if "--horoscope-weight" not in sys.argv:
            # Soft astrology a bit higher — wild shapes still lead
            args.horoscope_weight = 0.65
        args.dead_random_weight = 2.2  # unguessable shapes like all-low sum 79
        if "--ticket-from" not in sys.argv:
            args.ticket_from = "random"  # variety among weird top band

    # Loose mode defaults: soft biases, random among diverse top lines (avoids same 03/34 every run)
    if args.loose_shape:
        args.soft_long_due = True
        if not args.hard_horoscope and not args.horoscope_only:
            args.soft_horoscope = True
        if "--ticket-from" not in sys.argv:
            args.ticket_from = "random"
        if "--random-from" not in sys.argv:
            args.random_from = 40 if args.wild else 25
        if "-n" not in sys.argv and "--lines" not in sys.argv:
            args.lines = 40 if args.wild else 30
        if "--horoscope-weight" not in sys.argv and args.horoscope and not args.wild:
            args.horoscope_weight = 0.55
        if "--no-position-filter" not in sys.argv and "--position-band" not in sys.argv:
            args.no_position_filter = True

    args.horoscope_hard = bool(args.horoscope) and (
        args.hard_horoscope
        or (not args.soft_horoscope and not args.loose_shape and not args.wild)
    )
    # If horoscope set with soft flag / loose / wild: soft (unless horoscope-only)
    if args.horoscope and (
        args.soft_horoscope
        or args.wild
        or (args.loose_shape and not args.hard_horoscope)
    ):
        if not args.horoscope_only:
            args.horoscope_hard = False
    if args.horoscope_only:
        args.horoscope_hard = False  # pool is already restricted; min-hit filter unused
    if not hasattr(args, "dead_random_weight"):
        args.dead_random_weight = 1.15 if args.wild else 1.0

    if args.morning and not args.verbose:
        args.quiet = True
        args.explain = False

    if args.morning:
        run_morning(args)
        return

    ensure_seasonal_analysis(args.seasonal_file, args.refresh_seasonal, quiet=args.quiet)
    analysis = load_seasonal_analysis(args.seasonal_file)
    draws = load_draws(args.input)
    play_when = parse_play_date(args.play_date) or date.today()
    family_edge = apply_family_best(args, play_when)
    # Recompute hard/only flags after family-best may set --horoscope
    if args.horoscope:
        args.horoscope_hard = bool(
            args.hard_horoscope
            or (
                not args.soft_horoscope
                and not args.loose_shape
                and not args.wild
                and not args.horoscope_only
            )
        )
        if args.horoscope_only or args.soft_horoscope or args.wild:
            args.horoscope_hard = False
    out = build_seasonal_output(
        draws,
        analysis,
        play_when,
        args.seasonal_file,
        pool_size=args.pool,
        lookback=args.lookback,
        decay=args.decay,
        top_n=args.lines,
        seed=args.seed,
        position_filter=not args.no_position_filter,
        position_band=args.position_band,
        ticket_from=args.ticket_from,
        random_from=args.random_from,
        flat_stars=not args.no_flat_stars,
        exclude_stars=parse_exclude_stars(args.exclude_stars),
        seasonal_weight=args.seasonal_weight,
        long_due_gap=args.long_due_gap,
        long_due_min=args.long_due_min,
        horoscope_name=args.horoscope,
        horoscope_min_mains=args.horoscope_min_mains,
        horoscope_min_stars=args.horoscope_min_stars,
        horoscope_weight=args.horoscope_weight,
        horoscope_live=not args.no_live_horoscope,
        horoscope_place=args.horoscope_place,
        horoscope_hard=args.horoscope_hard,
        horoscope_only=args.horoscope_only,
        loose_shape=args.loose_shape,
        wild_shape=args.wild,
        soft_long_due=args.soft_long_due,
        dead_random_weight=getattr(args, "dead_random_weight", 1.15),
        include_enhanced_reference=False,
    )
    if family_edge:
        out["family_edge"] = family_edge
    if args.quiet:
        if family_edge and family_edge.get("winner"):
            w = family_edge.get("winner_detail") or {}
            print(
                f"Edge:   {family_edge['winner']} "
                f"({w.get('rashi')}/{w.get('nakshatra')}, "
                f"{w.get('tone')} {w.get('score'):+d})"
            )
        print_compact_ticket(out.get("play_line"))
    else:
        if family_edge:
            print_family_edge_banner(family_edge)
        print_seasonal_banner(out["seasonal_context"], args.seasonal_weight, args.seasonal_file)
        if out.get("horoscope", {}).get("profile"):
            print_horoscope_banner(out["horoscope"])
        print_seasonal_fusion_report(out)
        if args.explain and out.get("play_line"):
            print_morning_explanation(out)
            print_seasonal_explanation_extra(out)
    if not args.no_save:
        args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        if not args.quiet:
            print(f"Saved: {args.output}")


if __name__ == "__main__":
    main()
