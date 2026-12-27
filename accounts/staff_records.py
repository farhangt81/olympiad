from django.db import transaction
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission

from academics.models import Course, Olympiad
from olympiad.staff import StaffChoicePermission, StaffSerializer, StaffViewSet
from olympiad.digits import ascii_digits, digit_variants
from .record_identity import (
    IDENTIFIER_LENGTHS, LoginConflict, clean_identifier, matching_username, resolve_membership, save_record_login,
)
from .models import Profile, Teacher
from .profile_import import ImportProblem, can_import, import_profiles, workbook_template


class IdentifierField(serializers.CharField):
    def to_internal_value(self, data):
        instance = self.parent.instance
        if instance and isinstance(data, str) and data == self.get_attribute(instance):
            return data  # Older records may use a different login format.
        return clean_identifier(data, IDENTIFIER_LENGTHS[self.parent.Meta.model])


class RecordSerializer(StaffSerializer):
    def validate(self, attrs):
        instance = self.instance
        identifier = self.initial_data.get(self.identifier)
        if instance and identifier is not None:
            current = self.fields[self.identifier].get_attribute(instance)
            if identifier != current and matching_username(identifier) != current:
                raise serializers.ValidationError({self.identifier: "شناسهٔ حساب قابل تغییر نیست."})
            if self.identifier in attrs:
                attrs[self.identifier] = current
        # A teacher's mobile identifies the login. Never update an existing User.
        attrs.pop("user", None)
        scope = {field: attrs.get(field, getattr(instance, field, None)) for field in self.membership_fields}
        user = resolve_membership(self.Meta.model, instance, self.identifier,
                                  identifier.strip() if identifier else None, scope)
        if not instance:
            attrs["user"] = user
            if self.identifier in attrs:
                attrs[self.identifier] = user.username
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        try:
            save_record_login(validated_data["user"])
        except LoginConflict as exc:
            raise serializers.ValidationError({self.identifier: exc.message}) from exc
        return super().create(validated_data)


class ProfileSerializer(RecordSerializer):
    identifier = "national_code"
    membership_fields = ("course", "olympiad")
    national_code = IdentifierField()

    def validate_mobile_number(self, value):
        return ascii_digits(value)

    def validate_parent_mobile_number(self, value):
        return ascii_digits(value)

    class Meta:
        model = Profile
        fields = ["id", "national_code", "first_name", "last_name", "course", "olympiad", "year",
                  "gender", "grade", "education", "mobile_number", "parent_mobile_number", "province",
                  "city", "school_type", "school", "gmail"]


class ProfileListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        fields = ["id", "national_code", "first_name", "last_name", "course", "olympiad", "grade"]


class TeacherSerializer(RecordSerializer):
    identifier = "mobile_number"
    membership_fields = ("olympiad",)
    mobile_number = IdentifierField(source="user.username")

    class Meta:
        model = Teacher
        fields = ["id", "name", "mobile_number", "olympiad"]


class StaffRecords(StaffViewSet):
    filters = ("olympiad",)

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action == "list":
            for key in self.filters:
                value = self.request.query_params.get(key)
                if not value:
                    continue
                if key == "olympiad" and value == "none":
                    rows = rows.filter(olympiad__isnull=True)
                    continue
                if key in ("course", "olympiad"):
                    try:
                        value = serializers.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(value)
                    except serializers.ValidationError as exc:
                        raise serializers.ValidationError({key: exc.detail}) from exc
                if key == "grade":
                    rows = rows.filter(grade__in=digit_variants(value))
                else:
                    rows = rows.filter(**{key: value})
        return rows

    @action(detail=False, methods=["get"], permission_classes=[StaffChoicePermission])
    def choices(self, request):
        result = {"olympiads": Olympiad.objects.order_by("name", "pk").values("id", "name")}
        if self.queryset.model is Profile:
            result["courses"] = Course.objects.order_by("-semester", "name", "pk").values("id", "name", "semester")
        return Response(result)


class ProfileImportPermission(BasePermission):
    def has_permission(self, request, view):
        return can_import(request.user)


class StaffProfiles(StaffRecords):
    queryset = Profile.objects.order_by("last_name", "first_name", "pk")
    serializer_class = ProfileSerializer
    filters = ("course", "olympiad", "gender", "grade")
    search_fields = ("national_code", "first_name", "last_name", "mobile_number", "parent_mobile_number", "user__username")

    @action(detail=False, methods=["get", "post"], url_path="import", url_name="import",
            permission_classes=[ProfileImportPermission], parser_classes=[MultiPartParser])
    def import_excel(self, request):
        if request.method == "GET":
            return workbook_template()
        try:
            totals = import_profiles(request.FILES.get("file"), request.user)
        except ImportProblem as exc:
            return Response({"detail": exc.detail, "errors": exc.errors}, status=exc.status)
        return Response(totals)

    def get_serializer_class(self):
        return ProfileListSerializer if self.action == "list" else ProfileSerializer


class StaffTeachers(StaffRecords):
    queryset = Teacher.objects.order_by("name", "pk")
    serializer_class = TeacherSerializer
    search_fields = ("name", "user__username")

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action in ("list", "retrieve"):
            rows = rows.select_related("user")
        return rows
