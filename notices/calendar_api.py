from datetime import date

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from .calendar import calendar_events, student_series
from .colors import calendar_colors, event_color


def calendar_range(params):
    try:
        start = date.fromisoformat(params["from"])
        end = date.fromisoformat(params["to"])
    except (KeyError, ValueError):
        raise ValidationError("from and to must be ISO dates.")
    if not 1 <= (end - start).days <= 42:
        raise ValidationError("The calendar range must contain 1 to 42 days.")

    return start, end


def calendar_payload(series, start, end, *, staff=False, include_cancelled=False):
    days = calendar_events(series, start, end, include_cancelled=staff and include_cancelled)
    colors = calendar_colors({row.course.pk if row.course else None for rows in days.values() for row in rows})
    events = []
    for day in sorted(days):
        for row in days[day]:
            subject = row.olympiad
            event = {
                "seriesId": row.series_id, "originalDate": row.original_date, "date": day,
                "start": row.starts_at.isoformat(), "end": row.ends_at.isoformat(),
                "course": row.course.name if row.course else None, "semester": row.course.semester if row.course else None,
                "olympiad": subject.name if subject else None,
                "teacher": row.teacher.name, "topic": row.topic, "periods": row.number_of_period,
                "moved": row.is_moved, "link": row.course_link,
                "color": event_color(colors, row),
            }
            if staff:
                event.update(teacherId=row.teacher.pk, olympiadId=subject.pk if subject else None, version=row.version,
                             cancelled=row.cancelled)
            events.append(event)
    return {"from": start, "to": end, "events": events}


@method_decorator(never_cache, name="dispatch")
class StudentCalendarAPI(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        start, end = calendar_range(request.query_params)
        return Response(calendar_payload(student_series(request.user), start, end))
