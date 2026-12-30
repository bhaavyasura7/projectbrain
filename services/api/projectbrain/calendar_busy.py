"""Convert private calendar spans into anonymous weekday reservations."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from zoneinfo import ZoneInfo

from .scheduling import work_boundary, workday_hours


def merged_intervals(slots, zone, *, legacy=False):
    local = ZoneInfo(zone)

    def instant(value):
        value = datetime.fromisoformat(value)
        if value.tzinfo is None:
            value = value.replace(tzinfo=local)
            if not legacy and value.utcoffset() != value.replace(fold=1).utcoffset():
                raise ValueError("Use an explicit offset at timezone transitions")
        utc = value.astimezone(timezone.utc)
        utc.astimezone(local)  # Reject dates outside the project's representable range.
        return utc

    spans = []
    for slot in slots:
        start, end = instant(slot["start"]), instant(slot["end"])
        if end <= start:
            if legacy:
                # Old imports allowed nonexistent local clock times at DST changes.
                end = start + timedelta(hours=float(slot.get("hours", 0)))
            else:
                raise ValueError("Busy interval end must follow start")
        spans.append((start, end))
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def daily_windows(slots, zone, starts, ends):
    local = ZoneInfo(zone)
    first, last = date.fromisoformat(starts), date.fromisoformat(ends)
    limit = workday_hours()
    busy = {}
    for start, end in merged_intervals(slots, zone, legacy=True):
        day = max(first, start.astimezone(local).date())
        final = min(last, end.astimezone(local).date())
        while day <= final:
            if day.weekday() < 5:
                midnight = datetime.combine(day, time.min, local)
                left = max(start, midnight.astimezone(timezone.utc))
                right = end if day == date.max else min(
                    end, (midnight + timedelta(days=1)).astimezone(timezone.utc)
                )
                if right > left:
                    busy[day] = busy.get(day, timedelta()) + (right - left)
            if day == final:
                break
            day += timedelta(days=1)

    for day, duration in busy.items():
        # Round only after combining the day's spans. Never overstate availability.
        hours = Decimal(duration // timedelta(microseconds=1)) / 3_600_000_000
        hours = min(Decimal(limit), hours.quantize(Decimal("0.000001"), rounding=ROUND_CEILING))
        start = work_boundary(day.isoformat(), False, limit)
        yield start, start + limit, hours
