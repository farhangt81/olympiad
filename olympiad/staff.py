from django.conf import settings
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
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
from .digits import ascii_digits, digit_variants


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
def staff_page(request, model, component, options, switch):
    rights = capabilities(request.user, model)
    if not (rights["view"] or rights["add"]):
        raise PermissionDenied
    name = model._meta.model_name
    admin_route = "changelist" if rights["view"] else "add"
    classic = reverse(f"admin:{model._meta.app_label}_{name}_{admin_route}")
    if not settings.REACT_PORTAL_ENABLED or not getattr(settings, switch):
        return redirect(classic)
    config = {**options, "url": reverse(f"staff-{name}-list"),
              "permissions": rights, "csrf": get_token(request)}
    return render(request, "portal.html", {component: config, "classic_url": classic})


class StaffPermission(BasePermission):
    def has_permission(self, request, view):
        action = {"list": "view", "retrieve": "view", "create": "add", "update": "change",
                  "partial_update": "change", "destroy": "delete", "metadata": "view"}.get(view.action)
        return bool(action and capabilities(request.user, view.queryset.model)[action])


class StaffChoicePermission(BasePermission):
    def has_permission(self, request, view):
        rights = capabilities(request.user, view.queryset.model)
        return rights["view"] or rights["add"]


class StaffSerializer(serializers.ModelSerializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            return super().to_internal_value(data)
        writable = {key for key, field in self.fields.items() if not field.read_only}
        unknown = set(data) - writable
        if unknown:
            raise serializers.ValidationError({key: "این فیلد قابل ویرایش نیست." for key in unknown})
        # Shallow copy only when converting structured input, including multipart uploads.
        structured = {"starts_at", "ends_at", "bg_color", "date", "original_date", "gmail"}
        if structured.intersection(data):
            data = {key: ascii_digits(value) if key in structured else value for key, value in data.items()}
        return super().to_internal_value(data)


class StaffPagination(PageNumberPagination):
    page_size = 25


@method_decorator(never_cache, name="dispatch")
class StaffViewSet(viewsets.ModelViewSet):
    authentication_classes = [SessionAuthentication]
    permission_classes = [StaffPermission]
    pagination_class = StaffPagination
    renderer_classes = [JSONRenderer]
    parser_classes = [JSONParser]

    search_fields = ("name",)

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action in ("update", "partial_update", "destroy"):
            return rows.select_for_update()
        term = self.request.query_params.get("search", "").strip()
        if self.action == "list" and term:
            matches = Q()
            for variant in digit_variants(term):
                for field in self.search_fields:
                    matches |= Q(**{field + "__icontains": variant})
            rows = rows.filter(matches)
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
        try:
            with transaction.atomic():
                self.audit(obj, DELETION)
                self.perform_destroy(obj)
        except ProtectedError:
            return Response({"detail": "این مورد در رکوردهای دیگر استفاده شده و قابل حذف نیست."}, status=409)
        return Response(status=204)
