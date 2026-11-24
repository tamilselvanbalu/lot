"""
Family natal records for ticket bias (Lahiri + soft gochara).

Saved charts (preference only — does not change lottery odds):
  you       — 9 Mar 1991, Pollachi, early morning → Dhanu / Moola
  wife      — 28 Apr 1990, Nagercoil, ~00:00–05:00 → Rishabam / Rohini pada 4
  son       — 14 Jun 2014, Chennai, ~15:00 → Dhanu / Purva Ashadha pada 1
  daughter  — 21 Apr 2018, Udumalpet, ~10:00 → Mithuna / Ardra pada 3
"""

from __future__ import annotations

from typing import Any

from vedic_transit import (
    PLANET_DIGITS,
    numbers_from_digit,
    rashi_from_sidereal,
)

# --- Individuals -----------------------------------------------------------

YOU: dict[str, Any] = {
    "id": "you",
    "label": "You — Pollachi 1991-03-09 early morning (Moola)",
    "date": "1991-03-09",
    "time_local": None,
    "time_note": (
        "Early morning, exact time unknown. "
        "Lahiri Moon enters Moola ~05:00 IST — consistent with early-morning Moola."
    ),
    "timezone": "Asia/Kolkata",
    "place": "Pollachi, India",
    "lat": 10.658,
    "lon": 77.008,
    "declared": {
        "rashi": "Sagittarius",
        "rashi_sanskrit": "Dhanu",
        "nakshatra": "Moola",
        "nakshatra_lord": "Ketu",
        "pada": None,
        "moon_number": 7,
        "rashi_lord": "Jupiter",
        "rashi_numbers": (3, 9),
    },
    "use_declared": True,
}

WIFE: dict[str, Any] = {
    "id": "wife",
    "label": "Wife — Nagercoil 1990-04-28 early morning (Rohini)",
    "date": "1990-04-28",
    "time_local": "00:00-05:00",
    "time_note": "Early window locked for Rishabam/Rohini pada 4 (Lahiri).",
    "timezone": "Asia/Kolkata",
    "place": "Nagercoil, India",
    "lat": 8.1833,
    "lon": 77.4119,
    "declared": {
        "rashi": "Taurus",
        "rashi_sanskrit": "Rishabam",
        "nakshatra": "Rohini",
        "nakshatra_lord": "Moon",
        "pada": 4,
        "moon_number": 2,
        "rashi_lord": "Venus",
        "rashi_numbers": (6,),
    },
    "use_declared": True,
}

SON: dict[str, Any] = {
    "id": "son",
    "label": "Son — Chennai 2014-06-14 ~15:00 (Purva Ashadha)",
    "date": "2014-06-14",
    "time_local": "15:00",
    "time_note": "Chennai ~3 PM IST; Lagna Libra/Swati (approx).",
    "timezone": "Asia/Kolkata",
    "place": "Chennai, India",
    "lat": 13.0827,
    "lon": 80.2707,
    "declared": {
        "rashi": "Sagittarius",
        "rashi_sanskrit": "Dhanu",
        "nakshatra": "Purva Ashadha",
        "nakshatra_lord": "Venus",
        "pada": 1,
        "moon_number": 6,
        "rashi_lord": "Jupiter",
        "rashi_numbers": (3, 9),
        "lagna": "Libra",
    },
    "use_declared": True,
}

DAUGHTER: dict[str, Any] = {
    "id": "daughter",
    "label": "Daughter — Udumalpet 2018-04-21 ~10:00 (Ardra)",
    "date": "2018-04-21",
    "time_local": "10:00",
    "time_note": "Udumalpet ~10 AM IST; Lagna Mithuna/Mrigashira (approx).",
    "timezone": "Asia/Kolkata",
    "place": "Udumalpet, India",
    "lat": 10.5850,
    "lon": 77.2478,
    "declared": {
        "rashi": "Gemini",
        "rashi_sanskrit": "Mithuna",
        "nakshatra": "Ardra",
        "nakshatra_lord": "Rahu",
        "pada": 3,
        "moon_number": 4,
        "rashi_lord": "Mercury",
        "rashi_numbers": (5,),
        "lagna": "Gemini",
    },
    "use_declared": True,
}

FAMILY: dict[str, dict[str, Any]] = {
    "you": YOU,
    "dad": YOU,
    "teesen": YOU,
    "wife": WIFE,
    "son": SON,
    "daughter": DAUGHTER,
}

FAMILY_EDGE_ORDER: tuple[str, ...] = ("you", "wife", "son", "daughter")

# Backward-compatible alias used by older imports
NATAL = YOU

# Simplified Chandra-gochara favourites (common folk set)
GURU_OK_HOUSES = {2, 5, 7, 9, 11}
RAHU_OK_HOUSES = {3, 6, 10, 11}

# Soft friend/neutral/tough relative to natal nakshatra lord
_LORD_FRIENDS: dict[str, set[str]] = {
    "Ketu": {"Ketu", "Jupiter", "Mars", "Sun"},
    "Venus": {"Venus", "Mercury", "Saturn", "Moon"},
    "Moon": {"Moon", "Sun", "Mercury", "Jupiter"},
    "Rahu": {"Rahu", "Venus", "Saturn", "Mercury"},
    "Mercury": {"Mercury", "Venus", "Sun", "Rahu"},
    "Jupiter": {"Jupiter", "Sun", "Mars", "Moon", "Ketu"},
    "Sun": {"Sun", "Moon", "Jupiter", "Mars"},
    "Mars": {"Mars", "Sun", "Jupiter", "Moon"},
    "Saturn": {"Saturn", "Mercury", "Venus", "Rahu"},
}
_LORD_TOUGH: dict[str, set[str]] = {
    "Ketu": {"Saturn", "Rahu"},
    "Venus": {"Sun", "Moon"},
    "Moon": {"Rahu", "Ketu"},
    "Rahu": {"Sun", "Moon", "Mars"},
    "Mercury": {"Moon"},
    "Jupiter": {"Mercury", "Venus"},
    "Sun": {"Saturn", "Venus"},
    "Mars": {"Mercury", "Rahu"},
    "Saturn": {"Sun", "Moon", "Mars"},
}

_ALL_SIGNS = [
    "Aries",
    "Taurus",
    "Gemini",
    "Cancer",
    "Leo",
    "Virgo",
    "Libra",
    "Scorpio",
    "Sagittarius",
    "Capricorn",
    "Aquarius",
    "Pisces",
]


def list_family() -> list[str]:
    return list(FAMILY_EDGE_ORDER)


def get_natal(name: str | None) -> dict[str, Any]:
    if not name:
        return YOU
    key = name.strip().lower().replace("_", "-")
    if key not in FAMILY:
        known = ", ".join(FAMILY_EDGE_ORDER)
        raise SystemExit(f"Unknown family member '{name}'. Choose: {known}")
    return FAMILY[key]


def house_from_rashi(transit_sign: str, natal_moon_sign: str = "Sagittarius") -> int:
    """Whole-sign house of a transit sign counted from natal Moon rashi."""
    i0 = _ALL_SIGNS.index(natal_moon_sign)
    i1 = _ALL_SIGNS.index(transit_sign)
    return ((i1 - i0) % 12) + 1


def natal_number_pools(natal: dict[str, Any]) -> dict[str, Any]:
    """Build EuroMillions main/star pools from natal planet digits."""
    d = natal["declared"]
    digits: set[int] = set()
    digits.add(int(d["moon_number"]))
    digits.update(int(x) for x in d.get("rashi_numbers") or ())
    lord = d.get("rashi_lord")
    if lord and lord in PLANET_DIGITS:
        digits.add(PLANET_DIGITS[lord])
    nak_lord = d.get("nakshatra_lord")
    if nak_lord and nak_lord in PLANET_DIGITS:
        digits.add(PLANET_DIGITS[nak_lord])

    mains: set[int] = set()
    stars: set[int] = set()
    for digit in sorted(digits):
        m, s = numbers_from_digit(digit)
        mains.update(m)
        stars.update(s)

    core = sorted(
        {
            int(d["moon_number"]),
            *([int(x) for x in d.get("rashi_numbers") or ()]),
        }
    )
    # Expand a few core compounds into 1–50 for scoring emphasis
    core_mains = sorted(
        {
            n
            for c in core
            for n in numbers_from_digit(c)[0]
            if n <= 21 or n % 10 == c
        }
    )[:8]

    return {
        "digits": sorted(digits),
        "mains": sorted(mains),
        "stars": sorted(s for s in stars if 1 <= s <= 12),
        "core_mains": core_mains or sorted(mains)[:6],
    }


def natal_gochara_notes(sky: Any, natal: dict[str, Any] | None = None) -> dict[str, Any]:
    """Soft gochara of Guru/Rahu from natal Moon rashi."""
    natal = natal or YOU
    moon_sign = natal["declared"]["rashi"]
    sanskrit = natal["declared"].get("rashi_sanskrit", moon_sign)
    bodies = sky.bodies_sidereal
    guru_sign = sky.jupiter_rashi["name"]
    rahu_sign = rashi_from_sidereal(bodies["Rahu"])["name"]
    gh = house_from_rashi(guru_sign, moon_sign)
    rh = house_from_rashi(rahu_sign, moon_sign)

    notes: list[str] = []
    score = 0
    if gh in GURU_OK_HOUSES:
        notes.append(
            f"Natal {sanskrit} gochara: Guru in {guru_sign} (house {gh}) — favourable-leaning"
        )
        score += 1
    else:
        notes.append(f"Natal {sanskrit} gochara: Guru in {guru_sign} (house {gh}) — mixed")
    if rh in RAHU_OK_HOUSES:
        notes.append(
            f"Natal {sanskrit} gochara: Rahu in {rahu_sign} (house {rh}) — favourable-leaning"
        )
        score += 1
    else:
        notes.append(f"Natal {sanskrit} gochara: Rahu in {rahu_sign} (house {rh}) — mixed")

    return {
        "natal_moon_rashi": moon_sign,
        "guru_house": gh,
        "rahu_house": rh,
        "guru_sign": guru_sign,
        "rahu_sign": rahu_sign,
        "score": score,
        "notes": notes,
    }


def judge_natal_day(sky: Any, natal: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Soft daily judgment for any family natal vs today's Ireland/play sky.
    Higher score = more traditional 'edge' for that person today.
    """
    natal = natal or YOU
    d = natal["declared"]
    natal_nak = d["nakshatra"]
    natal_rashi = d["rashi"]
    natal_lord = d["nakshatra_lord"]
    rashi_lord = d.get("rashi_lord")
    sanskrit = d.get("rashi_sanskrit", natal_rashi)

    nak = sky.moon_nakshatra
    lord = nak["lord"]
    notes: list[str] = [
        f"Natal: {natal.get('label', natal.get('id'))} — {sanskrit} / {natal_nak}"
    ]
    score = 0

    if nak["name"] == natal_nak:
        notes.append(f"Moon transits birth star {natal_nak} — strongest match")
        score += 3
    elif lord == natal_lord:
        notes.append(
            f"Moon in {nak['name']} ({lord}) — same lord as birth star {natal_nak}"
        )
        score += 2
    elif lord in _LORD_FRIENDS.get(natal_lord, set()):
        notes.append(f"Moon lord {lord} is generally workable for {natal_nak}")
        score += 1
    elif lord in _LORD_TOUGH.get(natal_lord, set()):
        notes.append(f"Moon lord {lord} is traditionally more demanding for {natal_nak}")
        score -= 1
    else:
        notes.append(f"Moon in {nak['name']} ({lord}) — neutral for {natal_nak}")

    if sky.moon_rashi["name"] == natal_rashi:
        notes.append(f"Moon in birth rashi {sanskrit} — reinforces natal theme")
        score += 1

    if sky.jupiter_rashi["name"] == natal_rashi:
        notes.append(f"Jupiter in {sanskrit} — boost for natal Moon rashi")
        score += 1

    if sky.day_lord in {natal_lord, rashi_lord}:
        notes.append(
            f"Weekday lord {sky.day_lord} favours {sanskrit}/{natal_nak} numbers"
        )
        score += 1
    elif sky.day_lord == "Saturn" and natal_lord in {"Moon", "Sun"}:
        notes.append("Saturday (Saturn) — slower tone for Moon/Sun natives")
        score -= 1

    gochara = natal_gochara_notes(sky, natal)
    score += gochara["score"]
    notes.extend(gochara["notes"])

    if score >= 3:
        tone = "favourable"
    elif score >= 1:
        tone = "mixed-positive"
    elif score >= 0:
        tone = "neutral"
    else:
        tone = "cautious"

    focus = {natal_lord, rashi_lord, nak["lord"], sky.day_lord}
    focus.discard(None)

    return {
        "person": natal.get("id", "you"),
        "label": natal.get("label"),
        "tone": tone,
        "score": score,
        "notes": notes,
        "focus_planets": sorted(focus),
        "natal_gochara": gochara,
        "natal_rashi": natal_rashi,
        "natal_nakshatra": natal_nak,
    }
