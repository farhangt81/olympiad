"""Calendar reads shared by the student and staff interfaces."""
from collections import defaultdict
from datetime import timedelta
from types import SimpleNamespace

from django.db.models import Exists, OuterRef, Q

from accounts.models import Profile
from .models import CourseNotice, CourseNoticeException, CourseNoticeMove, CourseNoticeOverride


def student_series(user):
    profiles = Profile.objects.filter(user=user)
    exact_pair = profiles.filter(course_id=OuterRef("course_id"), olympiad_id=OuterRef("olympiad_id"))
    # SQL equality doesn't match NULL to NULL. A general enrollment matches general sessions.
    general_courses = profiles.filter(olympiad__isnull=True).values("course_id")
    return CourseNotice.objects.filter(
        Exists(exact_pair) | Q(olympiad__isnull=True, course_id__in=general_courses)
    )


def occurs_on(series, day):
    if not series.repeat_weekly:
        return day == series.start_date
    offset = (day - series.start_date).days
    return offset >= 0 and offset % 7 == 0 and (series.repeat_until is None or day <= series.repeat_until)


def occurrence_dates(series, start, end):
    first = series.start_date
    if not series.repeat_weekly:
        if start <= first < end:
            yield first
        return
    offset = max(0, (start - first).days + 6) // 7 * 7
    last = min(end - timedelta(days=1), series.repeat_until or end)
    for days in range(offset, (last - first).days + 1, 7):
        yield first + timedelta(days=days)


def occurrence(series, original, effective, change=None, *, cancellation=None):
    moved = isinstance(change, CourseNoticeMove)
    revision = cancellation or change
    return SimpleNamespace(
        cancelled=cancellation is not None,
        version=(f"{series.updated_at.isoformat()}/{revision._meta.model_name}/{revision.pk}/{revision.updated_at.isoformat()}"
                 if revision else series.updated_at.isoformat()),
        series_id=series.pk, original_date=original, occ_date=effective,
        course=series.course, olympiad=series.olympiad,
        starts_at=getattr(change, "starts_at", None) or series.starts_at,
        ends_at=getattr(change, "ends_at", None) or series.ends_at,
        teacher=getattr(change, "teacher", None) or series.teacher,
        topic=getattr(change, "topic", None) or series.topic,
        number_of_period=(change.number_of_period if change and change.number_of_period is not None
                          else series.number_of_period),
        course_link=(change.course_link if change and change.course_link is not None else series.course_link),
        is_moved=moved, has_override=change is not None,
    )


def calendar_events(series_qs, start, end, *, include_cancelled=False):
    """Expand [start, end), including moves even when the series has ended."""
    visible = Q(start_date__lt=end) & (
        Q(repeat_weekly=False, start_date__gte=start)
        | (Q(repeat_weekly=True) & (Q(repeat_until__isnull=True) | Q(repeat_until__gte=start)))
    )
    arrivals = CourseNoticeMove.objects.filter(new_date__gte=start, new_date__lt=end)
    series = series_qs.filter(visible | Q(pk__in=arrivals.values("series_id"))).select_related(
        "course", "olympiad", "teacher"
    ).in_bulk()
    interval = dict(series_id__in=series, date__gte=start, date__lt=end)
    exceptions = CourseNoticeException.objects.filter(**interval)
    if include_cancelled:
        cancellations = {(e.series_id, e.date): e for e in exceptions}
        excluded = set()
    else:
        cancellations = {}
        excluded = set(exceptions.values_list("series_id", "date"))
    overrides = {(o.series_id, o.date): o for o in
                 CourseNoticeOverride.objects.filter(**interval).select_related("teacher")}
    moves = CourseNoticeMove.objects.filter(series_id__in=series).filter(
        Q(original_date__gte=start, original_date__lt=end) | Q(new_date__gte=start, new_date__lt=end)
    ).select_related("teacher")

    events = defaultdict(list)
    for move in moves:
        excluded.add((move.series_id, move.original_date))
        if start <= move.new_date < end:
            events[move.new_date].append(occurrence(series[move.series_id], move.original_date, move.new_date, move))
    for item in series.values():
        for day in occurrence_dates(item, start, end):
            key = (item.pk, day)
            if key not in excluded:
                events[day].append(occurrence(item, day, day, overrides.get(key), cancellation=cancellations.get(key)))
    for rows in events.values():
        rows.sort(key=lambda row: (row.starts_at, row.ends_at, row.series_id, row.original_date))
    return events
