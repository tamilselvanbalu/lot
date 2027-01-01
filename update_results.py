#!/usr/bin/env python3
"""
Fetch latest EuroMillions results and update euromillions_last_5_years.json.

File name is historical; default window is **10 years** of draws.

Examples:
  python3 update_results.py                    # merge new draws (recent years)
  python3 update_results.py --full             # refetch all years in the window
  python3 update_results.py --full --years 10  # first-time 10-year build
  python3 update_results.py --dry-run          # preview only
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

API_YEAR = "https://api-euromillions.nunofcguerreiro.com/results/year/{year}?format=json"
SOURCE = "https://api-euromillions.nunofcguerreiro.com"
# Backups for when the main API lags behind (it often misses the latest draw)
BACKUP_PAGE = "https://www.euro-millions.com/results/{d:%d-%m-%Y}"
BACKUP_UK_XML = "https://www.national-lottery.co.uk/results/euromillions/draw-history/csv"
DRAW_WEEKDAYS = (1, 4)  # Tuesday, Friday


def fetch_year_curl(year: int) -> list[dict]:
    url = API_YEAR.format(year=year)
    proc = subprocess.run(
        ["curl", "-sL", url],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"curl failed for {year}: {proc.stderr}")
    if not proc.stdout.strip() or proc.stdout.startswith("No results found"):
        return []  # year has no draws yet (e.g. first days of January)
    raw = json.loads(proc.stdout)
    draws = []
    for item in raw:
        draws.append(
            {
                "date": item["date"],
                "numbers": sorted(item["numbers"]),
                "stars": sorted(item["stars"]),
            }
        )
    return draws


def _curl_text(url: str) -> str:
    proc = subprocess.run(
        ["curl", "-sL", "-m", "30", url], capture_output=True, text=True, timeout=60
    )
    return proc.stdout if proc.returncode == 0 else ""


def _valid_draw(numbers: list[int], stars: list[int]) -> bool:
    return (
        len(set(numbers)) == 5
        and len(set(stars)) == 2
        and all(1 <= n <= 50 for n in numbers)
        and all(1 <= s <= 12 for s in stars)
    )


def fetch_backup_page(d: date) -> dict | None:
    """One draw from euro-millions.com (None if the page has no result for that date)."""
    html = _curl_text(BACKUP_PAGE.format(d=d))
    block = re.search(r'id="ballsAscending">(.*?)</ul>', html, re.S)
    if not block:
        return None
    numbers = [int(x) for x in re.findall(r'resultBall ball">(\d+)<', block.group(1))]
    stars = [int(x) for x in re.findall(r'resultBall lucky-star">(\d+)<', block.group(1))]
    if not _valid_draw(numbers, stars):
        return None
    return {"date": d.isoformat(), "numbers": sorted(numbers), "stars": sorted(stars)}


def fetch_backup_uk_latest() -> dict | None:
    """Latest draw from the UK National Lottery feed (used to double-check)."""
    xml = _curl_text(BACKUP_UK_XML)
    m = re.search(r"<draw-date>(\d{4}-\d{2}-\d{2})</draw-date>", xml)
    if not m:
        return None
    numbers = [int(x) for x in re.findall(r'<ball number="\d">(\d+)</ball>', xml)]
    stars = [int(x) for x in re.findall(r'type="luckystar" number="\d">(\d+)<', xml)]
    if not _valid_draw(numbers, stars):
        return None
    return {"date": m.group(1), "numbers": sorted(numbers), "stars": sorted(stars)}


def expected_draw_dates(after: date, until: date) -> list[date]:
    """Tuesdays and Fridays later than `after`, up to and including `until`."""
    out = []
    d = after + timedelta(days=1)
    while d <= until:
        if d.weekday() in DRAW_WEEKDAYS:
            out.append(d)
        d += timedelta(days=1)
    return out


def fill_missing_from_backup(draws: list[dict], quiet: bool = False) -> tuple[list[dict], list[str]]:
    """
    Fetch any Tue/Fri draw the main API has not published yet.
    Returns (extra draws, dates still missing). Today's draw is not counted as
    missing because it only happens in the evening.
    """
    if not draws:
        return [], []
    today = date.today()
    latest = date.fromisoformat(max(d["date"] for d in draws))
    have = {d["date"] for d in draws}
    wanted = [d for d in expected_draw_dates(latest, today) if d.isoformat() not in have]
    if not wanted:
        return [], []
    uk = fetch_backup_uk_latest()
    extra: list[dict] = []
    still_missing: list[str] = []
    for d in wanted:
        found = fetch_backup_page(d)
        if uk and uk["date"] == d.isoformat():
            if found and found != uk:
                print(f"  {d}: backup sources disagree — skipped", file=sys.stderr)
                still_missing.append(d.isoformat())
                continue
            found = found or uk
        if found:
            extra.append(found)
            if not quiet:
                print(f"  {d}: added from backup source")
        elif d != today:
            still_missing.append(d.isoformat())
    return extra, still_missing


def years_for_window(years_back: int) -> list[int]:
    today = date.today()
    return list(range(today.year - years_back, today.year + 1))


def merge_draws(existing: list[dict], incoming: list[dict]) -> list[dict]:
    by_date: dict[str, dict] = {}
    for d in existing + incoming:
        by_date[d["date"]] = d
    merged = sorted(by_date.values(), key=lambda x: x["date"], reverse=True)
    return merged


def filter_from_date(draws: list[dict], from_date: date) -> list[dict]:
    cutoff = from_date.isoformat()
    return [d for d in draws if d["date"] >= cutoff]


def build_document(draws: list[dict], years_back: int) -> dict:
    today = date.today()
    from_d = date(today.year - years_back, today.month, today.day)
    filtered = filter_from_date(draws, from_d)
    if not filtered:
        return {
            "game": "EuroMillions",
            "source": SOURCE,
            "period": {
                "from": from_d.isoformat(),
                "to": today.isoformat(),
                "description": f"Last {years_back} years of EuroMillions draws",
            },
            "total_draws": 0,
            "draws": [],
        }
    return {
        "game": "EuroMillions",
        "source": SOURCE,
        "period": {
            "from": filtered[-1]["date"],
            "to": filtered[0]["date"],
            "description": f"Last {years_back} years of EuroMillions draws",
        },
        "total_draws": len(filtered),
        "draws": filtered,
    }


def load_existing(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("draws", [])


def print_summary(path: Path, before: int, doc: dict, added_dates: list[str]) -> None:
    after = doc["total_draws"]
    print(f"File: {path}")
    print(f"Draws: {before} → {after}  (+{after - before} net)")
    print(f"Date range: {doc['period']['from']} → {doc['period']['to']}")
    if added_dates:
        print(f"New draw dates: {', '.join(added_dates[:10])}" + (" ..." if len(added_dates) > 10 else ""))
    else:
        print("No new draws (already up to date).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update EuroMillions results JSON")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path(__file__).parent / "euromillions_last_5_years.json",
    )
    parser.add_argument(
        "--years",
        type=int,
        default=10,
        help="Keep draws within this many years (default 10)",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Refetch every year in the window (slower, complete refresh)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show changes without writing the file",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="No stdout (for use from hybrid_seasonal_draw --morning)",
    )
    args = parser.parse_args()

    existing = load_existing(args.output)
    before_dates = {d["date"] for d in existing}

    if args.full:
        fetch_years = years_for_window(args.years)
    else:
        y = date.today().year
        fetch_years = [y, y - 1]

    incoming: list[dict] = []
    if not args.quiet:
        print(f"Fetching years: {fetch_years}")
    for year in fetch_years:
        try:
            batch = fetch_year_curl(year)
            incoming.extend(batch)
            if not args.quiet:
                print(f"  {year}: {len(batch)} draws")
        except (json.JSONDecodeError, RuntimeError) as e:
            print(f"  {year}: FAILED — {e}", file=sys.stderr)

    if not incoming and not existing:
        raise SystemExit("No data fetched and no existing file. Check network or API.")

    merged = merge_draws(existing, incoming)
    extra, still_missing = fill_missing_from_backup(merged, quiet=args.quiet)
    if extra:
        merged = merge_draws(merged, extra)
    if still_missing:
        print(
            "WARNING: no result found for draw(s): " + ", ".join(still_missing),
            file=sys.stderr,
        )
    doc = build_document(merged, args.years)

    new_dates = [d["date"] for d in doc["draws"] if d["date"] not in before_dates]
    new_dates.sort(reverse=True)

    if not args.quiet:
        print_summary(args.output, len(existing), doc, new_dates)

    if args.dry_run:
        if not args.quiet:
            print("\n(dry-run — file not written)")
        return

    args.output.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not args.quiet:
        print(f"\nSaved: {args.output}")
        print("Run ticket: python3 hybrid_draw.py --morning --pool 50000")


if __name__ == "__main__":
    main()
