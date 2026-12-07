from hashlib import sha256

from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import APIException

from academics.staff_choices import CourseChoicesMixin
from olympiad.staff import StaffSerializer, StaffViewSet
from .colors import HEX_COLOR, color_scope_taken, lock_color_palette
from .models import CourseNoticeColor


def color_version(color):
    state = f"{color.pk}/{color.course_id}/{color.olympiad_id}/{color.bg_color}"
    return sha256(state.encode()).hexdigest()


class ColorConflict(APIException):
    status_code = 412
    default_detail = "این رنگ تغییر کرده است. فهرست را بازخوانی کنید."


class ColorFields(StaffSerializer):
    bg_color = serializers.RegexField(HEX_COLOR, max_length=7, error_messages={
        "invalid": "رنگ را با قالب #RRGGBB وارد کنید."
    })
    version = serializers.SerializerMethodField()
    course_name = serializers.CharField(source="course.name", read_only=True, allow_null=True)
    semester = serializers.IntegerField(source="course.semester", read_only=True, allow_null=True)
    olympiad_name = serializers.CharField(source="olympiad.name", read_only=True, allow_null=True)

    class Meta:
        model = CourseNoticeColor
        fields = ["id", "course", "course_name", "semester", "olympiad", "olympiad_name", "bg_color", "version"]
        extra_kwargs = {"course": {"required": True, "allow_null": True},
                        "olympiad": {"required": False, "allow_null": True}}
        validators = []  # Explicitly compare nulls for course defaults and unassigned classes.

    def get_version(self, obj):
        return color_version(obj)

    def validate_bg_color(self, value):
        return value.upper()

    def validate(self, attrs):
        obj = self.instance
        course = attrs.get("course", getattr(obj, "course", None))
        subject = attrs.get("olympiad", getattr(obj, "olympiad", None))
        scope = (getattr(course, "pk", None), getattr(subject, "pk", None))
        if obj is None or scope != (obj.course_id, obj.olympiad_id):
            if color_scope_taken(*scope, pk=getattr(obj, "pk", None)):
                raise serializers.ValidationError({"olympiad": "برای این کلاس و المپیاد قبلاً رنگ ثبت شده است."})
        return attrs


class StaffColors(CourseChoicesMixin, StaffViewSet):
    queryset = CourseNoticeColor.objects.order_by("course_id", "olympiad_id", "-pk")
    serializer_class = ColorFields
    search_fields = ("course__name", "olympiad__name")

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action in ("list", "retrieve"):
            return rows.select_related("course", "olympiad")
        return rows

    def get_object(self):
        obj = super().get_object()
        if self.action in ("update", "partial_update", "destroy"):
            if self.request.headers.get("If-Match") != f'"{color_version(obj)}"':
                raise ColorConflict()
        return obj

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        lock_color_palette()
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        lock_color_palette()
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        lock_color_palette()
        return super().destroy(request, *args, **kwargs)
