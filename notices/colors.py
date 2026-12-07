import re

from django.contrib.contenttypes.models import ContentType
from django.db.models import F, Q

from .models import CourseNoticeColor


HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}\Z")


def lock_color_palette():
    # NULL scopes can have duplicate rows under SQL unique_together. Serialize
    # palette writes before checking the scope, even when no color row exists yet.
    # This first write also acquires SQLite's write lock within the transaction.
    ContentType.objects.filter(app_label="notices", model="coursenoticecolor").update(model=F("model"))


def color_scope_taken(course_id, olympiad_id, pk):
    return CourseNoticeColor.objects.filter(course_id=course_id, olympiad_id=olympiad_id).exclude(pk=pk).exists()


def calendar_colors(course_ids=None):
    rows = CourseNoticeColor.objects.order_by("pk")
    if course_ids is not None:
        scope = Q(course_id__in=course_ids)
        if None in course_ids:
            scope |= Q(course__isnull=True)
        rows = rows.filter(scope)
    # Older databases may have duplicate nullable scopes. Keep the highest ID
    # effective in every calendar while staff can still manage each record.
    return {(course, subject): color for course, subject, color in rows.values_list("course_id", "olympiad_id", "bg_color")}


def event_color(colors, event):
    course = event.course.pk if event.course else None
    subject = event.olympiad.pk if event.olympiad else None
    return colors.get((course, subject), colors.get((course, None)))
