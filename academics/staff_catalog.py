from copy import copy

from django.core.exceptions import ValidationError as ModelValidationError
from rest_framework import serializers
from rest_framework.exceptions import APIException

from olympiad.staff import StaffSerializer, StaffViewSet
from .models import Course, Olympiad


class CourseSerializer(StaffSerializer):
    class Meta:
        model = Course
        fields = ["id", "name", "semester"]

    def validate(self, attrs):
        candidate = copy(self.instance) if self.instance else Course()
        for field, value in attrs.items():
            setattr(candidate, field, value)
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
    default_detail = "این کلاس به کلاس دیگری مرتبط است و قابل حذف نیست."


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
