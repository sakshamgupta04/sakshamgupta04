from datetime import date

from scripts.svg_streak import calculate, render_streak


def test_yesterday_keeps_streak_alive():
    days = {date(2026, 12, 10): 2, date(2026, 12, 11): 1}
    assert calculate(days, date(2026, 12, 12)) == (3, 2, 2)
    assert calculate(days, date(2026, 12, 13)) == (3, 0, 2)


def test_today_extends_streak():
    days = {date(2026, 12, 9): 1, date(2026, 12, 11): 2, date(2026, 12, 12): 3}
    assert calculate(days, date(2026, 12, 12)) == (6, 2, 2)


def test_missing_data_does_not_display_zero():
    svg = render_streak(None, None, "dark")
    assert "Contribution data unavailable" in svg
    assert ">0</text>" not in svg
