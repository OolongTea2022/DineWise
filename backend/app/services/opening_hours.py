"""Tell if a place is open now, from an OpenStreetMap "opening_hours" text.

We only handle the common forms we have in our data, like:
    Mo-Fr 08:00-20:00; Sa-Su 10:00-18:00
    Mo-Sa 11:30-22:00, Su 13:30-22:00
    Mo-Th 12:00-14:30,17:30-22:00; Fr,Sa 12:00-23:00
    Mo-Sa 17:00-04:00            (closes after midnight)
    Tu 14:00-23:00+              ("+" means open end; we treat it as midnight)
    24/7
Anything else gives None, which means "we do not know".
"""

import re
from datetime import datetime, timedelta

DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
TIME_RANGE = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})(\+?)$")
OPEN_END = re.compile(r"^(\d{1,2}):(\d{2})\+$")
HOLIDAY = re.compile(r"^(PH|SH|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b")
DAY_PART = re.compile(r"^((?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?)$")


def _days(text: str) -> list[int] | None:
    """'Mo-Fr' -> [0..4], 'Fr,Sa' -> [4, 5], 'Su-Th' -> [6, 0, 1, 2, 3]."""
    result: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not DAY_PART.match(part):
            return None
        if "-" in part:
            start, end = (DAYS.index(d) for d in part.split("-"))
            day = start
            while True:
                result.append(day)
                if day == end:
                    break
                day = (day + 1) % 7
        else:
            result.append(DAYS.index(part))
    return result


def _minutes(hour: str, minute: str) -> int:
    return int(hour) * 60 + int(minute)


def _ranges(text: str) -> list[tuple[int, int]] | None:
    """'12:00-14:30,17:30-22:00' -> [(720, 870), (1050, 1320)] in minutes from midnight."""
    result = []
    for part in text.split(","):
        part = part.strip()
        match = TIME_RANGE.match(part)
        if match:
            start = _minutes(match.group(1), match.group(2))
            end = _minutes(match.group(3), match.group(4))
            if end <= start:
                end += 24 * 60  # closes after midnight
            result.append((start, end))
            continue
        match = OPEN_END.match(part)
        if match:
            result.append((_minutes(match.group(1), match.group(2)), 24 * 60))
            continue
        return None
    return result


def parse(spec: str) -> dict[int, list[tuple[int, int]]] | None:
    """{weekday (0 = Monday): [(start, end) in minutes]} or None if we cannot read it."""
    spec = spec.strip()
    if spec == "24/7":
        return {day: [(0, 24 * 60)] for day in range(7)}
    # Rules are split by ";" and sometimes by ", " before a new day group.
    rules = re.split(r";|,\s+(?=(?:Mo|Tu|We|Th|Fr|Sa|Su)\b)", spec)
    week: dict[int, list[tuple[int, int]]] = {}
    waiting_days: list[int] = []  # "Sa, Su 07:00-16:00" is split into "Sa" and "Su 07:00-..."
    for rule in rules:
        rule = rule.strip()
        if not rule:
            continue
        if HOLIDAY.match(rule):
            continue  # "PH off", "Dec 25 off", "Nov Th[4] off": we skip holidays
        if TIME_RANGE.match(rule.split(",")[0].strip()) or OPEN_END.match(rule):
            day_text, time_text = "Mo-Su", rule  # only times: every day
        elif " " in rule:
            day_text, time_text = rule.split(" ", 1)
        else:
            days_only = _days(rule)
            if days_only is None:
                return None
            waiting_days += days_only
            continue
        days = _days(day_text)
        if days is None:
            return None
        days = waiting_days + days
        waiting_days = []
        if time_text.strip() in ("off", "closed"):
            for day in days:
                week[day] = []
            continue
        ranges = _ranges(time_text.replace(" ", ""))
        if ranges is None:
            return None
        for day in days:
            week[day] = ranges  # a later rule replaces an earlier one, like in OSM
    return week or None


def is_open(spec: str | None, when: datetime) -> bool | None:
    """True or False if we can tell, None if the hours are missing or too unusual."""
    if not spec:
        return None
    week = parse(spec)
    if week is None:
        return None
    now = when.hour * 60 + when.minute
    today = when.weekday()
    for start, end in week.get(today, []):
        if start <= now < end:
            return True
    # Still open from yesterday after midnight?
    yesterday = (when - timedelta(days=1)).weekday()
    for _start, end in week.get(yesterday, []):
        if end > 24 * 60 and now < end - 24 * 60:
            return True
    return False


def next_change(spec: str | None, when: datetime) -> tuple[bool, datetime] | None:
    """(is open at `when`, the time that changes): (True, closing time) or (False, opening time).

    None if we cannot read the hours, or if the place never opens in the next 7 days.
    For 24/7 places the closing time is a week away.
    """
    if not spec:
        return None
    week = parse(spec)
    if week is None:
        return None
    midnight = when.replace(hour=0, minute=0, second=0, microsecond=0)
    spans = []
    for offset in range(-1, 8):
        day = midnight + timedelta(days=offset)
        for start, end in week.get(day.weekday(), []):
            spans.append((day + timedelta(minutes=start), day + timedelta(minutes=end)))
    spans.sort()
    # Join spans that touch, like "Mo-Su 00:00-24:00" or "12:00-15:00,15:00-22:00".
    joined: list[list[datetime]] = []
    for start, end in spans:
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    for start, end in joined:
        if start <= when < end:
            return True, end
        if start > when:
            return False, start
    return None
