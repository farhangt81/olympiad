from copy import copy

from django.conf import settings
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError as ModelValidationError
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .models import Course, Olympiad


def capabilities(user, model):
    opts = model._meta
    rights = {
        action: user.is_active and user.is_staff and user.has_perm(f"{opts.app_label}.{action}_{opts.model_name}")
        for action in ("view", "add", "change", "delete")
    }
    rights["view"] = rights["view"] or rights["change"]
    return rights


@never_cache
@login_required(login_url="login")
def catalog_page(request, model):
    rights = capabilities(request.user, model)
    if not (rights["view"] or rights["add"]):
        raise PermissionDenied
    name = model._meta.model_name
    admin_route = "changelist" if rights["view"] else "add"
    classic = reverse(f"admin:academics_{name}_{admin_route}")
    if not settings.REACT_PORTAL_ENABLED:
        return redirect(classic)
    config = {"course": model is Course, "url": reverse(f"staff-{name}-list"),
              "permissions": rights, "csrf": get_token(request)}
    return render(request, "portal.html", {"catalog": config, "classic_url": classic})


class CatalogPermission(BasePermission):
    def has_permission(self, request, view):
        action = {"list": "view", "retrieve": "view", "create": "add", "update": "change",
                  "partial_update": "change", "destroy": "delete", "metadata": "view"}.get(view.action)
        return bool(action and capabilities(request.user, view.queryset.model)[action])


class CatalogSerializer(serializers.ModelSerializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            return super().to_internal_value(data)
        writable = {key for key, field in self.fields.items() if not field.read_only}
        unknown = set(data) - writable
        if unknown:
            raise serializers.ValidationError({key: "این فیلد قابل ویرایش نیست." for key in unknown})
        return super().to_internal_value(data)


class CourseSerializer(CatalogSerializer):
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


class OlympiadSerializer(CatalogSerializer):
    class Meta:
        model = Olympiad
        fields = ["id", "name"]


class CatalogPagination(PageNumberPagination):
    page_size = 25


@method_decorator(never_cache, name="dispatch")
class CatalogViewSet(viewsets.ModelViewSet):
    authentication_classes = [SessionAuthentication]
    permission_classes = [CatalogPermission]
    pagination_class = CatalogPagination
    renderer_classes = [JSONRenderer]
    parser_classes = [JSONParser]

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action in ("update", "partial_update", "destroy"):
            return rows.select_for_update()
        if self.action == "list":
            rows = rows.filter(name__icontains=self.request.query_params.get("search", "").strip())
        return rows

    def audit(self, obj, flag):
        LogEntry.objects.log_actions(user_id=self.request.user.pk, queryset=[obj], action_flag=flag)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        self.audit(serializer.save(), ADDITION)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        self.audit(serializer.save(), CHANGE)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        obj = self.get_object()
        if isinstance(obj, Course) and obj.source_courses.exists():
            return Response({"detail": "ابتدا ارتباط این کلاس رفع اشکال را از کلاس‌های دیگر بردارید."}, status=409)
        try:
            with transaction.atomic():
                self.audit(obj, DELETION)
                obj.delete()
        except ProtectedError:
            return Response({"detail": "این مورد در رکوردهای دیگر استفاده شده و قابل حذف نیست."}, status=409)
        return Response(status=204)


class StaffCourses(CatalogViewSet):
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


class StaffOlympiads(CatalogViewSet):
    queryset = Olympiad.objects.order_by("name", "pk")
    serializer_class = OlympiadSerializer
