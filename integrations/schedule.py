from datetime import datetime

from django.utils.timezone import get_default_timezone
from rest_framework import serializers

from notices.calendar import calendar_events
from notices.calendar_api import calendar_range
from notices.models import CourseNotice

from .base import IntegrationListView, filter_catalog
from .identity import teacher_id


class OccurrenceSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    series_id = serializers.IntegerField()
    original_date = serializers.DateField()
    date = serializers.DateField(source="occ_date")
    starts_at = serializers.SerializerMethodField()
    ends_at = serializers.SerializerMethodField()
    course_id = serializers.IntegerField(source="course.pk", allow_null=True)
    olympiad_id = serializers.IntegerField(source="olympiad.pk", allow_null=True)
    teacher_id = serializers.SerializerMethodField()
    topic = serializers.CharField()
    periods = serializers.IntegerField(source="number_of_period")
    schedule_status = serializers.SerializerMethodField()

    def get_id(self, row):
        # A move changes the effective date, never the identity of this occurrence.
        return f"{row.series_id}:{row.original_date.isoformat()}"

    def get_starts_at(self, row):
        return datetime.combine(row.occ_date, row.starts_at, get_default_timezone()).isoformat()

    def get_ends_at(self, row):
        return datetime.combine(row.occ_date, row.ends_at, get_default_timezone()).isoformat()

    def get_teacher_id(self, row):
        return teacher_id(row.teacher.user_id)

    def get_schedule_status(self, row):
        if row.cancelled:
            return "cancelled"
        return "moved" if row.is_moved else "scheduled"


class CalendarView(IntegrationListView):
    serializer_class = OccurrenceSerializer
    allowed_filters = ("course_id", "olympiad_id", "from", "to")

    def get_queryset(self):
        params = self.request.query_params
        start, end = calendar_range(params)
        if start.isoformat() != params["from"] or end.isoformat() != params["to"]:
            raise serializers.ValidationError("Use YYYY-MM-DD for from and to.")
        series = filter_catalog(CourseNotice.objects.all(), params)
        days = calendar_events(series, start, end, include_cancelled=True)
        return [row for day in sorted(days) for row in days[day]]
