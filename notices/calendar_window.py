from datetime import date, timedelta
from urllib.parse import urlencode

import jdatetime


DAY = timedelta(days=1)


def saturday(day):
    return day - timedelta(days=(day.weekday() - 5) % 7)


def calendar_window(params, today, *, default_mode="day"):
    mode = (params.get("view") or default_mode).strip().lower()
    if mode not in ("day", "week", "month"):
        mode = default_mode
    try:
        keys = ("week", "date") if mode == "week" else ("date", "week")
        anchor = date.fromisoformat(params.get(keys[0]) or params.get(keys[1]) or today.isoformat())
        if mode == "month" and ("jy" in params or "jm" in params):
            anchor = jdatetime.date(int(params["jy"]), int(params["jm"]), 1).togregorian()
        # Leave room for adjacent Jalali months and conversion at date boundaries.
        if not 2 <= jdatetime.date.fromgregorian(date=anchor).year <= 9000:
            anchor = today
    except (ValueError, KeyError, OverflowError):
        anchor = today
    if mode == "month":
        jalali = jdatetime.date.fromgregorian(date=anchor)
        first = jalali.replace(day=1).togregorian()
        following = first + 32 * DAY
        following = jdatetime.date.fromgregorian(date=following).replace(day=1).togregorian()
        start, end = saturday(first), saturday(following - DAY) + 7 * DAY
        previous, after = first - DAY, following
    elif mode == "week":
        start = saturday(anchor)
        end = start + 7 * DAY
        previous, after = anchor - 7 * DAY, anchor + 7 * DAY
    else:
        start, end = anchor, anchor + DAY
        previous, after = anchor - DAY, anchor + DAY

    def link(view, day):
        return "?" + urlencode({"view": view, "date": day.isoformat()})

    return {
        "mode": mode, "anchor": anchor.isoformat(), "today": today.isoformat(),
        "start": start.isoformat(), "end": end.isoformat(),
        "days": [(start + i * DAY).isoformat() for i in range((end - start).days)],
        "previous": link(mode, previous), "next": link(mode, after),
        "current": link(mode, today),
    }
