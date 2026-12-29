import re
from datetime import date, datetime, timezone

from rest_framework import serializers

from academics.models import Course, ImportantFile, Olympiad, Session
from .base import IntegrationListView, filter_catalog
from .identity import teacher_id


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ("id", "name", "semester", "support_course_id")


class CourseList(IntegrationListView):
    queryset = Course.objects.order_by("pk")
    serializer_class = CourseSerializer


class OlympiadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Olympiad
        fields = ("id", "name")


class OlympiadList(IntegrationListView):
    queryset = Olympiad.objects.order_by("pk")
    serializer_class = OlympiadSerializer


def updated_since(value):
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                            r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])", value):
            raise ValueError
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise serializers.ValidationError({"updated_since": "Use a timestamp with offset, e.g. 2027-01-01T10:00:00Z."})


class TrackedList(IntegrationListView):
    allowed_filters = ("course_id", "olympiad_id", "updated_since")

    def get_queryset(self):
        params = self.request.query_params
        rows = filter_catalog(super().get_queryset(), params)
        if "updated_since" in params:
            rows = rows.filter(updated_at__gte=updated_since(params["updated_since"]))
        return rows


class LessonList(TrackedList):
    allowed_filters = (*TrackedList.allowed_filters, "from", "to")

    def get_queryset(self):
        rows = super().get_queryset()
        dates = {}
        for key in ("from", "to"):
            if key in self.request.query_params:
                raw = self.request.query_params[key]
                try:
                    dates[key] = date.fromisoformat(raw)
                    if dates[key].isoformat() != raw:
                        raise ValueError
                except ValueError:
                    raise serializers.ValidationError({key: "Use YYYY-MM-DD."})
        if "from" in dates and "to" in dates and dates["from"] >= dates["to"]:
            raise serializers.ValidationError("'to' must be later than 'from'.")
        if "from" in dates:
            rows = rows.filter(date__gte=dates["from"])
        if "to" in dates:
            rows = rows.filter(date__lt=dates["to"])
        return rows


class SessionSerializer(serializers.ModelSerializer):
    number = serializers.IntegerField(source="number_of_session")
    teacher_id = serializers.SerializerMethodField()

    class Meta:
        model = Session
        fields = ("id", "course_id", "olympiad_id", "teacher_id", "number", "title", "section", "topic",
                  "date", "updated_at")

    def get_teacher_id(self, row):
        return teacher_id(row.teacher.user_id)


class SessionList(LessonList):
    queryset = Session.objects.select_related("teacher").order_by("pk")
    serializer_class = SessionSerializer


def attachment_status(field, unavailable):
    # Report the database state only. Listing materials must never contact Parspack.
    if field:
        return "attached"
    return "unavailable" if unavailable else "pending"


class MaterialSerializer(serializers.ModelSerializer):
    session_id = serializers.IntegerField(source="pk")
    lecture_note_status = serializers.SerializerMethodField()
    practice_status = serializers.SerializerMethodField()

    class Meta:
        model = Session
        fields = ("session_id", "course_id", "olympiad_id", "video_status", "lecture_note_status",
                  "practice_status", "updated_at")

    def get_lecture_note_status(self, row):
        return attachment_status(row.lecture_note, row.lecture_note_not_exist)

    def get_practice_status(self, row):
        return attachment_status(row.practice, row.practice_not_exist)


class MaterialList(LessonList):
    queryset = Session.objects.order_by("pk")
    serializer_class = MaterialSerializer


class ImportantFileSerializer(serializers.ModelSerializer):
    number = serializers.IntegerField(source="number_of_file")
    has_file = serializers.SerializerMethodField()

    class Meta:
        model = ImportantFile
        fields = ("id", "course_id", "olympiad_id", "number", "title", "has_file", "updated_at")

    def get_has_file(self, row):
        return bool(row.file)


class ImportantFileList(TrackedList):
    queryset = ImportantFile.objects.order_by("pk")
    serializer_class = ImportantFileSerializer
