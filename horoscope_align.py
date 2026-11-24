"""
Family + Sagittarius/Moola alignment with optional live Vedic transit overlay.

Birth-profile numbers stay fixed; when live=True they merge with today's
Moon nakshatra / weekday / planet positions for the play place (Ireland).

Use --family-best to pick whoever has the strongest natal edge today.

EuroMillions odds are unchanged — soft preference only.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from natal_birth import (
    DAUGHTER,
    FAMILY_EDGE_ORDER,
    SON,
    WIFE,
    YOU,
    get_natal,
    list_family,
    natal_number_pools,
)
from vedic_transit import (
    compute_sky,
    judge_for_moola_sagittarius,
    live_number_sets,
    resolve_place,
)


def _profile_from_natal(key: str, natal: dict[str, Any]) -> dict[str, Any]:
    pools = natal_number_pools(natal)
    d = natal["declared"]
    return {
        "label": natal["label"],
        "mains": tuple(pools["mains"]),
        "stars": tuple(pools["stars"]),
        "core_mains": tuple(pools["core_mains"]),
        "notes": (
            f"{d.get('rashi_sanskrit')}/{d.get('nakshatra')}: "
            f"digits {pools['digits']} → mains/stars pools."
        ),
        "birth_theme": f"{d.get('nakshatra', '').lower().replace(' ', '-')}-"
        f"{d.get('rashi', '').lower()}",
        "natal": natal,
        "person": natal.get("id", key),
    }


PROFILES: dict[str, dict[str, Any]] = {
    "sagittarius-moola": _profile_from_natal("you", YOU),
    "you": _profile_from_natal("you", YOU),
    "wife": _profile_from_natal("wife", WIFE),
    "son": _profile_from_natal("son", SON),
    "daughter": _profile_from_natal("daughter", DAUGHTER),
}

# Keep classic label text for dad profile
PROFILES["sagittarius-moola"]["label"] = "Dhanu + Moola (Pollachi natal)"
PROFILES["sagittarius-moola"]["notes"] = (
    "Natal Dhanu/Moola (9 Mar 1991 Pollachi, early morning): "
    "Jupiter 3 & 9, Ketu/Moola 7 (also 19 potency). Compounds in 1–50."
)

DEFAULT_PROFILE = "sagittarius-moola"
FAMILY_PROFILES: tuple[str, ...] = FAMILY_EDGE_ORDER


def list_profiles() -> list[str]:
    return sorted(PROFILES)


def get_profile(name: str | None) -> dict[str, Any] | None:
    """Static birth profile only (no live sky)."""
    if not name:
        return None
    key = name.strip().lower().replace("_", "-")
    if key not in PROFILES:
        known = ", ".join(list_profiles())
        raise SystemExit(f"Unknown --horoscope '{name}'. Choose: {known}")
    return dict(PROFILES[key])


def resolve_horoscope_profile(
    name: str | None,
    play_when: date | None = None,
    *,
    live: bool = True,
    place: str = "ireland",
) -> dict[str, Any] | None:
    """
    Birth profile, optionally merged with today's transit numbers for `place`.
    """
    base = get_profile(name)
    if base is None:
        return None

    profile = dict(base)
    profile["mains"] = list(base["mains"])
    profile["stars"] = list(base["stars"])
    profile["core_mains"] = list(base.get("core_mains") or ())
    profile["live"] = False
    profile["transit"] = None
    profile["judgment"] = None
    profile["person"] = base.get("person") or name

    if not live:
        profile["label"] = f"{base['label']} (static)"
        return profile

    resolve_place(place)  # validate
    sky = compute_sky(play_when or date.today(), place_name=place)
    natal = base.get("natal")
    judgment = judge_for_moola_sagittarius(sky, natal=natal)
    live_nums = live_number_sets(sky, judgment)

    birth_mains = set(profile["mains"])
    birth_stars = set(profile["stars"])
    live_mains = set(live_nums["mains"])
    live_stars = set(live_nums["stars"])

    # Prefer intersection for filter core; union for scoring pool
    overlap_mains = sorted(birth_mains & live_mains)
    overlap_stars = sorted(birth_stars & live_stars)
    merged_mains = sorted(birth_mains | live_mains)
    merged_stars = sorted(birth_stars | live_stars)

    # Scoring uses full merge; filter prefers today's emphasis ∩ birth when possible
    filter_mains = overlap_mains if len(overlap_mains) >= 3 else merged_mains
    filter_stars = overlap_stars if len(overlap_stars) >= 1 else merged_stars

    profile["mains"] = filter_mains
    profile["stars"] = filter_stars
    profile["score_mains"] = merged_mains
    profile["score_stars"] = merged_stars
    profile["live_mains"] = sorted(live_mains)
    profile["live_stars"] = sorted(live_stars)
    profile["overlap_mains"] = overlap_mains
    profile["overlap_stars"] = overlap_stars
    profile["core_mains"] = sorted(
        set(profile["core_mains"]) | set(overlap_mains[:6])
    )
    profile["live"] = True
    profile["transit"] = sky.as_dict()
    profile["judgment"] = judgment
    profile["natal"] = natal
    profile["live_sources"] = live_nums["sources"]
    tone = judgment.get("tone", "neutral")
    nak = sky.moon_nakshatra["name"]
    who = profile.get("person") or name
    profile["label"] = (
        f"{base['label']} + live {place.title()} "
        f"(Moon in {nak}, {tone})"
    )
    profile["edge_person"] = who
    return profile


def rank_family_edge(
    play_when: date | None = None,
    *,
    place: str = "ireland",
    members: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """
    Score each family natal vs today's sky; return ranking + winner.
    Preference / folklore only — does not change lottery odds.
    """
    when = play_when or date.today()
    resolve_place(place)
    sky = compute_sky(when, place_name=place)
    members = members or FAMILY_PROFILES

    ranking: list[dict[str, Any]] = []
    for person in members:
        natal = get_natal(person)
        judgment = judge_for_moola_sagittarius(sky, natal=natal)
        ranking.append(
            {
                "person": person,
                "label": natal.get("label"),
                "rashi": natal["declared"].get("rashi_sanskrit"),
                "nakshatra": natal["declared"].get("nakshatra"),
                "score": judgment.get("score", 0),
                "tone": judgment.get("tone"),
                "notes": (judgment.get("notes") or [])[:3],
            }
        )

    ranking.sort(key=lambda r: (-int(r["score"]), r["person"]))
    winner = ranking[0] if ranking else None
    return {
        "when_local": sky.when_local.isoformat(timespec="minutes"),
        "place": sky.place["label"],
        "moon_nakshatra": sky.moon_nakshatra,
        "moon_rashi": sky.moon_rashi["name"],
        "day_lord": sky.day_lord,
        "ranking": ranking,
        "winner": winner["person"] if winner else None,
        "winner_detail": winner,
    }


def resolve_family_best_profile(
    play_when: date | None = None,
    *,
    live: bool = True,
    place: str = "ireland",
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Pick best family member today and return (name, live profile, edge report)."""
    edge = rank_family_edge(play_when, place=place)
    winner = edge["winner"] or "you"
    profile = resolve_horoscope_profile(
        winner, play_when, live=live, place=place
    )
    assert profile is not None
    profile["family_edge"] = edge
    profile["edge_person"] = winner
    return winner, profile, edge


def line_meets_horoscope(
    main: list[int],
    stars: list[int],
    profile: dict[str, Any],
    min_mains: int = 2,
    min_stars: int = 1,
) -> bool:
    mains = set(profile["mains"])
    star_set = set(profile["stars"])
    return (
        sum(1 for n in main if n in mains) >= min_mains
        and sum(1 for s in stars if s in star_set) >= min_stars
    )


def line_is_horoscope_only(
    main: list[int],
    stars: list[int],
    profile: dict[str, Any],
) -> bool:
    """True when every ball is from the horoscope main/star pools."""
    mains = set(profile.get("score_mains") or profile["mains"])
    star_set = set(profile.get("score_stars") or profile["stars"])
    return set(main).issubset(mains) and set(stars).issubset(star_set)


def horoscope_draw_pools(profile: dict[str, Any]) -> tuple[list[int], list[int]]:
    """Pools used when --horoscope-only (prefer full score sets)."""
    mains = sorted(set(profile.get("score_mains") or profile["mains"]))
    stars = sorted(set(profile.get("score_stars") or profile["stars"]))
    return mains, stars


def score_horoscope_fit(
    main: list[int],
    stars: list[int],
    profile: dict[str, Any],
    main_gaps: dict[int, int] | None = None,
    main_tiers: dict[int, str] | None = None,
    long_due_gap: int = 15,
    weight: float = 1.0,
) -> tuple[float, dict[str, Any]]:
    """Soft bonus: birth + live hits; extra for overlap / overdue / cold."""
    score_mains = set(profile.get("score_mains") or profile["mains"])
    score_stars = set(profile.get("score_stars") or profile["stars"])
    live_mains = set(profile.get("live_mains") or ())
    live_stars = set(profile.get("live_stars") or ())
    overlap_mains = set(profile.get("overlap_mains") or ())
    overlap_stars = set(profile.get("overlap_stars") or ())
    core = set(profile.get("core_mains") or ())
    main_gaps = main_gaps or {}
    main_tiers = main_tiers or {}

    hit_mains = sorted(n for n in main if n in score_mains)
    hit_stars = sorted(s for s in stars if s in score_stars)
    live_main_hits = [n for n in hit_mains if n in live_mains]
    live_star_hits = [s for s in hit_stars if s in live_stars]
    overlap_main_hits = [n for n in hit_mains if n in overlap_mains]
    overlap_star_hits = [s for s in hit_stars if s in overlap_stars]
    core_hits = [n for n in hit_mains if n in core]
    overdue = [
        {"number": n, "gap": main_gaps.get(n, 0)}
        for n in hit_mains
        if main_gaps.get(n, 0) >= long_due_gap
    ]
    cold_hits = [n for n in hit_mains if main_tiers.get(n) == "cold"]

    # Mild bonuses so history/seasonal still compete
    pts = 0.0
    pts += 2.0 * len(hit_mains)
    pts += 3.0 * len(hit_stars)
    pts += 2.5 * len(live_main_hits)
    pts += 3.0 * len(live_star_hits)
    pts += 3.5 * len(overlap_main_hits)
    pts += 4.0 * len(overlap_star_hits)
    pts += 1.5 * len(core_hits)
    pts += 2.0 * len(overdue)
    pts += 1.5 * len(cold_hits)

    judgment = profile.get("judgment") or {}
    tone = judgment.get("tone")
    if tone == "favourable":
        pts *= 1.15
    elif tone == "cautious":
        pts *= 0.9

    total = round(pts * weight, 2)
    breakdown = {
        "profile": profile.get("label", ""),
        "person": profile.get("edge_person") or profile.get("person"),
        "horoscope_total": total,
        "aligned_mains": hit_mains,
        "aligned_stars": hit_stars,
        "live_mains": live_main_hits,
        "live_stars": live_star_hits,
        "overlap_mains": overlap_main_hits,
        "overlap_stars": overlap_star_hits,
        "core_mains": core_hits,
        "overdue_aligned": overdue,
        "cold_aligned": cold_hits,
        "live": bool(profile.get("live")),
        "judgment_tone": tone,
        "weight": weight,
    }
    return total, breakdown


__all__ = [
    "PROFILES",
    "DEFAULT_PROFILE",
    "FAMILY_PROFILES",
    "list_profiles",
    "list_family",
    "get_profile",
    "resolve_horoscope_profile",
    "rank_family_edge",
    "resolve_family_best_profile",
    "line_meets_horoscope",
    "line_is_horoscope_only",
    "horoscope_draw_pools",
    "score_horoscope_fit",
]
