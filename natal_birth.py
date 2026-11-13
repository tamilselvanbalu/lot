"""
Personal natal record for Dhanu / Moola ticket bias.

Birth: 9 Mar 1991, Pollachi, India — early morning (time uncertain).
Family / chart tradition: Dhanu Rashi + Moola Nakshatra.

Lahiri + Skyfield that morning: Moon enters Moola (~0° Dhanu) around 05:00 IST.
So "early morning + Moola" is consistent with roughly pre-dawn / ~5 AM onward;
an exact clock time is not required for Moon-rashi pools (Lagna would need time).
"""

from __future__ import annotations

from typing import Any

from vedic_transit import rashi_from_sidereal

# Pollachi, Tamil Nadu
NATAL: dict[str, Any] = {
    "label": "Natal — Pollachi 1991-03-09 early morning (Moola)",
    "date": "1991-03-09",
    "time_local": None,  # unknown; mom: early morning
    "time_note": (
        "Early morning, exact time unknown. "
        "Lahiri Moon enters Moola ~05:00 IST that day — consistent with early-morning Moola."
    ),
    "timezone": "Asia/Kolkata",
    "place": "Pollachi, India",
    "lat": 10.658,
    "lon": 77.008,
    # Family / stated chart — used for Dhanu–Moola pools & gochara
    "declared": {
        "rashi": "Sagittarius",
        "rashi_sanskrit": "Dhanu",
        "nakshatra": "Moola",
        "nakshatra_lord": "Ketu",
        "moon_number": 7,  # Ketu
        "rashi_lord": "Jupiter",
        "rashi_numbers": (3, 9),
    },
    "computed_lahiri": {
        "moola_starts_approx_ist": "05:00",
        "note": (
            "At 02:30 IST Moon is still late Jyeshtha/Scorpio (~1.2° before Moola). "
            "From ~05:00 IST Moon is in Moola/Dhanu. Exact Lagna not used (time unknown)."
        ),
    },
    "use_declared": True,
}

# Simplified Chandra-gochara favourites (common folk set)
GURU_OK_HOUSES = {2, 5, 7, 9, 11}
RAHU_OK_HOUSES = {3, 6, 10, 11}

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


def house_from_rashi(transit_sign: str, natal_moon_sign: str = "Sagittarius") -> int:
    """Whole-sign house of a transit sign counted from natal Moon rashi."""
    i0 = _ALL_SIGNS.index(natal_moon_sign)
    i1 = _ALL_SIGNS.index(transit_sign)
    return ((i1 - i0) % 12) + 1


def natal_gochara_notes(sky: Any, natal: dict[str, Any] | None = None) -> dict[str, Any]:
    """Soft gochara of Guru/Rahu from natal Moon (declared Dhanu)."""
    natal = natal or NATAL
    moon_sign = natal["declared"]["rashi"]
    bodies = sky.bodies_sidereal
    guru_sign = sky.jupiter_rashi["name"]
    rahu_sign = rashi_from_sidereal(bodies["Rahu"])["name"]
    gh = house_from_rashi(guru_sign, moon_sign)
    rh = house_from_rashi(rahu_sign, moon_sign)

    notes: list[str] = []
    score = 0
    if gh in GURU_OK_HOUSES:
        notes.append(
            f"Natal Dhanu gochara: Guru in {guru_sign} (house {gh}) — favourable-leaning"
        )
        score += 1
    else:
        notes.append(f"Natal Dhanu gochara: Guru in {guru_sign} (house {gh}) — mixed")
    if rh in RAHU_OK_HOUSES:
        notes.append(
            f"Natal Dhanu gochara: Rahu in {rahu_sign} (house {rh}) — favourable-leaning"
        )
        score += 1
    else:
        notes.append(f"Natal Dhanu gochara: Rahu in {rahu_sign} (house {rh}) — mixed")

    return {
        "natal_moon_rashi": moon_sign,
        "guru_house": gh,
        "rahu_house": rh,
        "guru_sign": guru_sign,
        "rahu_sign": rahu_sign,
        "score": score,
        "notes": notes,
    }
