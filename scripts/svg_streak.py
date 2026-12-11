"""Render contribution streaks from GitHub's own contribution calendar."""
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import re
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


def fetch_graphql_calendar(handle: str, today: date) -> dict[date, int]:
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
    if any(start + timedelta(days=i) not in days for i in range(364)):
        raise ValueError("Incomplete contribution calendar")
    return days


class CalendarParser(HTMLParser):
    """Read public contribution calendar cells and tooltip counts."""
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tooltips = {}
        self.target = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("data-date") and attrs.get("id"):
            self.cells[attrs["id"]] = attrs
        if tag == "tool-tip" and attrs.get("for"):
            self.target = attrs["for"]
            self.parts = []

    def handle_data(self, data):
        if self.target:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.target:
            self.tooltips[self.target] = "".join(self.parts).strip()
            self.target = None


def parse_public_calendar(html: str, start: date, today: date) -> dict[date, int]:
    parser = CalendarParser()
    parser.feed(html)
    days = {}
    for key, attrs in parser.cells.items():
        day = date.fromisoformat(attrs["data-date"])
        if not start <= day <= today:
            continue
        raw = attrs.get("data-count")
        tip = parser.tooltips.get(key, "")
        match = re.search(r"\b([\d,]+)\s+contributions?\b", tip, re.I)
        if raw is not None and raw.isdecimal():
            count = int(raw)
        elif match:
            count = int(match.group(1).replace(",", ""))
        elif re.search(r"\bno contributions?\b", tip, re.I):
            count = 0
        else:
            continue
        days[day] = count
    return days


def fetch_public_calendar(handle: str, today: date) -> dict[date, int]:
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", handle):
        raise ValueError("Invalid GitHub login")
    start = today - timedelta(days=364)
    response = requests.get(
        f"https://github.com/users/{handle}/contributions",
        params={"from": start.isoformat(), "to": today.isoformat()},
        headers={"Accept": "text/html", "User-Agent": "Profile-Streak-Calendar/1.0"},
        timeout=20, allow_redirects=False,
    )
    response.raise_for_status()
    days = parse_public_calendar(response.text, start, today)
    # GitHub may not have published today's cell yet in the local timezone.
    if any(start + timedelta(days=i) not in days for i in range(364)):
        raise ValueError("Incomplete public contribution calendar")
    return days


def fetch_calendar(handle: str, today: date) -> dict[date, int]:
    try:
        return fetch_graphql_calendar(handle, today)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return fetch_public_calendar(handle, today)


def streak_ranges(days: dict[date, int], today: date) -> list[str]:
    active = sorted(day for day, count in days.items() if count > 0 and day <= today)
    runs = []
    for day in active:
        if runs and day - runs[-1][1] == timedelta(days=1):
            runs[-1] = (runs[-1][0], day)
        else:
            runs.append((day, day))

    def fmt(pair):
        if pair is None:
            return "No active streak"
        if pair[0].year != pair[1].year:
            return f"{pair[0]:%b %d, %Y} – {pair[1]:%b %d, %Y}"
        return f"{pair[0]:%b %d} – {pair[1]:%b %d, %Y}"

    current = runs[-1] if runs and (today - runs[-1][1]).days <= 1 else None
    longest = max(runs, key=lambda pair: (pair[1] - pair[0]).days, default=None)
    return [fmt((today - timedelta(days=364), today)), fmt(current), fmt(longest)]


def render_streak(stats, fetched, theme: str, stale: bool = False, ranges=None) -> str:
    """Compact classic streak card with original theme colors."""
    dark = theme == "dark"
    ink = "#57D9D0" if dark else "#087E8B"
    blue = "#79A8FF" if dark else "#275DAD"
    purple = "#C792EA" if dark else "#9B4DCA"
    muted = "#9CA3AF" if dark else "#6B7280"
    border = "#30363D" if dark else "#D0D7DE"
    root = Element("svg", xmlns="http://www.w3.org/2000/svg", width="620",
                   height="170", viewBox="0 0 620 170", role="img")
    SubElement(root, "title").text = "GitHub contribution streak — last 365 days"

    def label(x, y, value, color, size, weight="400"):
        SubElement(root, "text", x=str(x), y=str(y), fill=color,
                   **{"font-family": "Verdana, sans-serif", "font-size": str(size),
                      "font-weight": weight, "text-anchor": "middle"}).text = str(value)

    SubElement(root, "rect", x="1", y="1", width="618", height="168", rx="5",
               fill="none", stroke=border)
    for x in (207, 413):
        SubElement(root, "line", x1=str(x), y1="24", x2=str(x), y2="143", stroke=border)
    SubElement(root, "path", d="M 300 23 A 38 38 0 1 0 320 23",
               fill="none", stroke=blue, **{"stroke-width": "3.5", "stroke-linecap": "round"})
    SubElement(root, "path", d="M310 8 C320 18 320 23 316 28 C312 34 301 31 301 23 C301 18 305 16 305 13 C306 19 310 19 310 8 Z",
               fill=purple)
    values = stats if stats is not None else ("—", "—", "—")
    details = ranges if ranges and len(ranges) == 3 else ("Last 365 days", "Consecutive days", "Consecutive days")
    for x, value, name, detail in zip((104, 310, 516), values,
                              ("Total Contributions", "Current Streak", "Longest Streak"), details):
        number = f"{value:,}" if isinstance(value, int) else value
        label(x, 69, number, purple if x == 310 else blue, 27 if len(str(number)) <= 4 else 20, "700")
        label(x, 118, name, purple if x == 310 else ink, 14, "600")
        label(x, 139, detail, muted, 9 if len(detail) > 25 else 10)
    label(310, 158, ("Cached · " if stale else "Updated · ") + fetched
          if fetched else "Contribution data unavailable; awaiting refresh", muted, 9)
    return tostring(root, encoding="unicode")


def write_streak_svgs(handle: str, output_dir: Path, cache_path: Path, offline: bool) -> None:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    cache = cache_path.with_name("streak_summary.json")
    stats = fetched = ranges = None
    stale = True
    if not offline:
        try:
            days = fetch_calendar(handle, today)
            stats = calculate(days, today)
            ranges = streak_ranges(days, today)
            fetched = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"handle": handle, "stats": stats, "fetched": fetched, "ranges": ranges}) + "\n",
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
                ranges = data.get("ranges")
        except (ValueError, KeyError, TypeError, OSError):
            pass
    output_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        (output_dir / f"stats-streak-{theme}.svg").write_text(
            render_streak(stats, fetched, theme, stale, ranges), encoding="utf-8")
