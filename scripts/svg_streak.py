"""Render contribution streaks from GitHub's own contribution calendar."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring
from zoneinfo import ZoneInfo
import json
import os

import requests


def calculate(days: dict[date, int], today: date) -> tuple[int, int, int]:
    """Allow yesterday's streak to remain active until today's day ends."""
    active = {day for day, count in days.items() if count > 0 and day <= today}
    current = longest = run = 0
    previous = None
    for day in sorted(active):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    cursor = today if today in active else today - timedelta(days=1)
    while cursor in active:
        current += 1
        cursor -= timedelta(days=1)
    return sum(count for day, count in days.items() if day <= today), current, longest


def fetch_calendar(handle: str, today: date) -> dict[date, int]:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise ValueError("GitHub token unavailable")
    query = """query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) { contributionsCollection(from: $from, to: $to) {
        contributionCalendar { weeks { contributionDays { date contributionCount } } }
      } }
    }"""
    start = today - timedelta(days=364)
    response = requests.post(
        "https://api.github.com/graphql",
        headers={"Authorization": f"Bearer {token}"},
        json={"query": query, "variables": {"login": handle,
              "from": start.isoformat() + "T00:00:00Z",
              "to": today.isoformat() + "T23:59:59Z"}},
        timeout=20, allow_redirects=False,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise ValueError("GitHub contribution query failed")
    weeks = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {}
    for week in weeks:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            count = item["contributionCount"]
            if type(count) is not int or count < 0:
                raise ValueError("Invalid contribution count")
            if start <= day <= today:
                days[day] = count
    # Refuse incomplete responses rather than presenting misleading zeroes.
    if any(start + timedelta(days=i) not in days for i in range(365)):
        raise ValueError("Incomplete contribution calendar")
    return days


def render_streak(stats, fetched, theme: str, stale: bool = False) -> str:
    dark = theme == "dark"
    ink = "#57D9D0" if dark else "#087E8B"
    blue = "#79A8FF" if dark else "#275DAD"
    purple = "#C792EA" if dark else "#9B4DCA"
    muted = "#9CA3AF" if dark else "#6B7280"
    root = Element("svg", xmlns="http://www.w3.org/2000/svg", width="620",
                   height="172", viewBox="0 0 620 172", role="img")
    SubElement(root, "title").text = "GitHub contribution streak — last 365 days"
    def label(x, y, value, color, size):
        SubElement(root, "text", x=str(x), y=str(y), fill=color,
                   **{"font-family": "Verdana, sans-serif", "font-size": str(size),
                      "text-anchor": "middle"}).text = str(value)
    values = stats if stats is not None else ("—", "—", "—")
    for x, value, name in zip((105, 310, 515), values,
                              ("Total Contributions", "Current Streak", "Longest Streak")):
        label(x, 84, value, purple if x == 310 else blue, 30)
        label(x, 116, name, ink, 15)
    SubElement(root, "circle", cx="310", cy="72", r="48", fill="none",
               stroke=blue, **{"stroke-width": "3"})
    label(310, 147, "Last 365 days · GitHub contribution calendar", muted, 11)
    label(310, 162, ("Cached · " if stale else "Updated · ") + fetched
          if fetched else "Contribution data unavailable; awaiting refresh", muted, 10)
    return tostring(root, encoding="unicode")


def write_streak_svgs(handle: str, output_dir: Path, cache_path: Path, offline: bool) -> None:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    cache = cache_path.with_name("streak_summary.json")
    stats = fetched = None
    stale = True
    if not offline:
        try:
            days = fetch_calendar(handle, today)
            stats = calculate(days, today)
            fetched = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"handle": handle, "stats": stats, "fetched": fetched}) + "\n",
                             encoding="utf-8")
            stale = False
        except (requests.RequestException, ValueError, KeyError, TypeError, OSError):
            print("Streak calendar refresh unavailable; retaining last verified result.")
    if stats is None and cache.exists():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data["handle"] == handle and len(data["stats"]) == 3 and all(
                type(n) is int and n >= 0 for n in data["stats"]
            ):
                stats, fetched = data["stats"], data["fetched"]
        except (ValueError, KeyError, TypeError, OSError):
            pass
    output_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        (output_dir / f"stats-streak-{theme}.svg").write_text(
            render_streak(stats, fetched, theme, stale), encoding="utf-8")
