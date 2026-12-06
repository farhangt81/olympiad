from copy import copy

from django.core.exceptions import ValidationError as ModelValidationError
from rest_framework import serializers
from rest_framework.exceptions import APIException

from olympiad.staff import StaffSerializer, StaffViewSet, capabilities
from .models import Course, Olympiad


class CourseSerializer(StaffSerializer):
    support_name = serializers.CharField(source="support_course.name", read_only=True, default=None)

    class Meta:
        model = Course
        fields = ["id", "name", "semester", "support_course", "support_name"]

    def to_internal_value(self, data):
        if isinstance(data, dict) and data.get("support_course") is not None:
            if not capabilities(self.context["request"].user, Course)["view"]:
                raise serializers.ValidationError({"support_course": "برای انتخاب کلاس مرتبط، دسترسی مشاهده لازم است."})
        return super().to_internal_value(data)

    def validate(self, attrs):
        candidate = copy(self.instance) if self.instance else Course()
        for field, value in attrs.items():
            setattr(candidate, field, value)
        if candidate.support_course_id:
            # Serialize linking a course with edits to the target's semester.
            target = Course.objects.select_for_update().filter(pk=candidate.support_course_id).first()
            if target is None:
                raise serializers.ValidationError({"support_course": "کلاس مرتبط دیگر موجود نیست."})
            candidate.support_course = target
        try:
            candidate.clean()
        except ModelValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        return attrs


class OlympiadSerializer(StaffSerializer):
    class Meta:
        model = Olympiad
        fields = ["id", "name"]


class SupportCourseInUse(APIException):
    status_code = 409
    default_detail = "ابتدا ارتباط این کلاس رفع اشکال را از کلاس‌های دیگر بردارید."


class StaffCourses(StaffViewSet):
    def perform_destroy(self, instance):
        if instance.source_courses.exists():
            raise SupportCourseInUse()
        super().perform_destroy(instance)

    queryset = Course.objects.order_by("-semester", "name", "pk")
    serializer_class = CourseSerializer

    def get_queryset(self):
        rows = super().get_queryset()
        semester = self.request.query_params.get("semester")
        if self.action in ("list", "retrieve"):
            rows = rows.select_related("support_course")
        if self.action == "list" and semester:
            field = serializers.IntegerField(min_value=-2147483648, max_value=2147483647)
            try:
                value = field.run_validation(semester)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({"semester": exc.detail}) from exc
            rows = rows.filter(semester=value)
        return rows


class StaffOlympiads(StaffViewSet):
    queryset = Olympiad.objects.order_by("name", "pk")
    serializer_class = OlympiadSerializer
