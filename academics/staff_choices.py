from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.autocomplete import teacher_choices
from olympiad.staff import StaffChoicePermission
from .models import Course, Olympiad


def filter_id(raw_value, field):
    try:
        return serializers.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(raw_value)
    except serializers.ValidationError as exc:
        raise serializers.ValidationError({field: exc.detail}) from exc


class CourseChoicesMixin:
    @action(detail=False, methods=["get"], permission_classes=[StaffChoicePermission])
    def choices(self, request):
        return Response({
            "courses": Course.objects.order_by("-semester", "name", "pk").values("id", "name", "semester"),
            "olympiads": Olympiad.objects.order_by("name", "pk").values("id", "name"),
        })


class TeacherChoicesMixin:
    @action(detail=False, methods=["get"], permission_classes=[StaffChoicePermission])
    def teachers(self, request):
        subject = request.query_params.get("olympiad")
        if subject:
            subject = filter_id(subject, "olympiad")
        rows = teacher_choices(subject, request.query_params.get("search"))
        return self.get_paginated_response(self.paginate_queryset(rows.values("id", "name")))
