"""Public holidays by country, computed from the law's own rules.

Only the days a cold message must not go out on. Colombia's are fixed by Ley 51 de
1983 (the "Ley Emiliani"): some stay on their date, most move to the next Monday,
and the Easter ones follow Easter Sunday. Computing them, instead of listing years,
means the calendar never runs out. Working notes, not legal advice.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache


def _easter(year: int) -> date:
    """Easter Sunday (Gregorian), by the anonymous Gregorian algorithm."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _next_monday(d: date) -> date:
    """``d`` itself when it is a Monday, else the Monday after it."""
    return d + timedelta(days=(7 - d.weekday()) % 7)


@lru_cache(maxsize=64)
def colombia(year: int) -> dict[date, str]:
    easter = _easter(year)
    fixed = {
        date(year, 1, 1): "Año Nuevo",
        date(year, 5, 1): "Día del Trabajo",
        date(year, 7, 20): "Día de la Independencia",
        date(year, 8, 7): "Batalla de Boyacá",
        date(year, 12, 8): "Inmaculada Concepción",
        date(year, 12, 25): "Navidad",
        easter - timedelta(days=3): "Jueves Santo",
        easter - timedelta(days=2): "Viernes Santo",
    }
    moved = {
        date(year, 1, 6): "Reyes Magos",
        date(year, 3, 19): "San José",
        date(year, 6, 29): "San Pedro y San Pablo",
        date(year, 8, 15): "Asunción de la Virgen",
        date(year, 10, 12): "Día de la Raza",
        date(year, 11, 1): "Todos los Santos",
        date(year, 11, 11): "Independencia de Cartagena",
        easter + timedelta(days=39): "Ascensión del Señor",
        easter + timedelta(days=60): "Corpus Christi",
        easter + timedelta(days=68): "Sagrado Corazón",
    }
    out = dict(fixed)
    for d, name in moved.items():
        out[_next_monday(d)] = name
    return out


CALENDARS = {"co": colombia}


def known(country: str) -> bool:
    return (country or "").strip().lower() in CALENDARS


def is_holiday(country: str, day: date) -> bool:
    cal = CALENDARS.get((country or "").strip().lower())
    return bool(cal) and day in cal(day.year)


def holiday_name(country: str, day: date) -> str:
    cal = CALENDARS.get((country or "").strip().lower())
    return cal(day.year).get(day, "") if cal else ""
