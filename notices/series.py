"""Series-wide scheduling changes. Call writes inside a transaction with the series locked."""
from copy import copy
from datetime import timedelta
from hashlib import sha256

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .calendar import occurs_on


def series_version(series):
    """Include child edits and deletions, even those made through the classic admin."""
    digest = sha256(f"{series.pk}:{series.updated_at.isoformat()}".encode())
    for rows in (series.exceptions, series.overrides, series.moves):
        digest.update(rows.model._meta.label.encode())
        for pk, updated in rows.order_by("pk").values_list("pk", "updated_at").iterator():
            digest.update(f"/{pk}:{updated.isoformat()}".encode())
    return digest.hexdigest()


def apply_series_edit(series, values, actor, *, cut=None):
    split = cut is not None and cut != series.start_date
    target = copy(series)
    for key, value in values.items():
        setattr(target, key, value)
    overrides, exceptions, moves = series.overrides.all(), series.exceptions.all(), series.moves.all()
    if split:
        overrides = overrides.filter(date__gte=cut)
        exceptions = exceptions.filter(date__gte=cut)
        moves = moves.filter(original_date__gte=cut)

    if target.olympiad_id and target.olympiad_id != series.olympiad_id:
        for rows in (overrides, moves):
            custom_teachers = rows.filter(teacher__isnull=False).exclude(teacher_id=series.teacher_id)
            if custom_teachers.exclude(teacher__olympiad_id=target.olympiad_id).exists():
                raise ValidationError({"olympiad": "استاد اختصاصی یکی از جلسات با المپیاد جدید سازگار نیست."})

    # A pure split keeps the same recurrence on the retained side of the cut.
    if (target.start_date != (cut or series.start_date) or target.repeat_weekly != series.repeat_weekly
            or target.repeat_until != series.repeat_until):
        dates = set(overrides.values_list("date", flat=True)) | set(exceptions.values_list("date", flat=True))
        moved_dates = list(moves.values_list("original_date", "new_date"))
        dates.update(source for source, _ in moved_dates)
        if any(occurs_on(series, day) and not occurs_on(target, day) for day in dates):
            raise ValidationError({"start_date_jalali": "بازهٔ جدید یک جلسه با تغییر ثبت‌شده را کنار می‌گذارد."})
        if any(not occurs_on(series, day) and occurs_on(target, day) for _, day in moved_dates):
            raise ValidationError({"start_date_jalali": "تاریخ جدید با یک جلسهٔ جابه‌جاشده تداخل دارد."})

    if split:
        # Keep the original bounds on the new series unless the request changes them.
        target.pk = None
        target.created_by = actor
    target.updated_by = actor
    target.save(force_insert=split)

    # Existing moves and overrides may contain full snapshots. Propagate changed
    # defaults to matching snapshot fields, preserving individually different values.
    stamp = {"updated_by": actor, "updated_at": timezone.now()}
    for field in ("topic", "teacher_id", "starts_at", "ends_at", "number_of_period", "course_link"):
        previous, revised = getattr(series, field), getattr(target, field)
        if previous is not None and previous != revised:
            for rows in (overrides, moves):
                rows.filter(**{field: previous}).update(**{field: revised}, **stamp)

    if split:
        for rows in (overrides, exceptions, moves):
            rows.update(series=target, **stamp)
        series.repeat_until = cut - timedelta(days=1)
        series.updated_by = actor
        series.save(update_fields=["repeat_until", "updated_by", "updated_at"])
        LogEntry.objects.log_actions(actor.pk, [series], CHANGE, change_message=f"تفکیک از {cut} به برنامه {target.pk}")
        LogEntry.objects.log_actions(actor.pk, [target], ADDITION, change_message=f"ادامهٔ برنامه {series.pk} از {cut}")
    else:
        LogEntry.objects.log_actions(actor.pk, [target], CHANGE, change_message="ویرایش کل برنامهٔ کلاس")
    return target
