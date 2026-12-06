from django.contrib.admin.models import ADDITION, CHANGE
from django.core.validators import URLValidator
from django.db.models import Q
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from academics.models import Course, Olympiad
from olympiad.staff import StaffSerializer, StaffViewSet, capabilities
from .models import Notice, TeacherNotice


class AudienceField(serializers.Field):
    """Replace all targeting columns together when the publisher changes the audience."""

    def to_representation(self, notice):
        if notice.show_to_all:
            return {"type": "broadcast"}
        student = isinstance(notice, Notice)
        recipient = notice.user_national_code if student else notice.user_mobile_number
        if recipient:
            return {"type": "individual", "recipient": recipient}
        group = {}
        if student and notice.course_id:
            group["course"] = notice.course_id
        if notice.olympiad_id:
            group["olympiad"] = notice.olympiad_id
        return {"type": "group", **group} if group else {"type": "unassigned"}

    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError("مخاطب را مشخص کنید.")
        student = self.parent.Meta.model is Notice
        id_field = "user_national_code" if student else "user_mobile_number"
        kind = data.get("type")
        group_keys = {"course", "olympiad"} if student else {"olympiad"}
        if kind == "broadcast":
            allowed = {"type"}
        elif kind == "individual":
            allowed = {"type", "recipient"}
        elif kind == "group":
            allowed = {"type"} | group_keys
        else:
            raise serializers.ValidationError("نوع مخاطب را انتخاب کنید.")
        if data.keys() - allowed:
            raise serializers.ValidationError("فیلدهای مخاطب با نوع انتخاب‌شده سازگار نیستند.")

        values = {"show_to_all": kind == "broadcast", id_field: None, "olympiad": None}
        if student:
            values["course"] = None
        if kind == "individual":
            code = data.get("recipient")
            length = 10 if student else 11
            if not isinstance(code, str) or len(code) != length or not code.isdecimal():
                raise serializers.ValidationError(f"شناسهٔ مخاطب باید دقیقاً {length} رقم باشد.")
            values[id_field] = code
        if kind == "group":
            if not any(data.get(key) is not None for key in group_keys):
                raise serializers.ValidationError("حداقل یک گروه را انتخاب کنید.")
            for key, model in [("course", Course), ("olympiad", Olympiad)]:
                if data.get(key) is not None:
                    field = serializers.PrimaryKeyRelatedField(
                        queryset=model.objects.all(),
                        pk_field=serializers.IntegerField(min_value=1, max_value=2**63 - 1),
                    )
                    values[key] = field.run_validation(data[key])
        return values


class StudentNoticeSerializer(StaffSerializer):
    audience = AudienceField(source="*")
    link = serializers.URLField(required=False, allow_null=True, allow_blank=True, max_length=200,
                                validators=[URLValidator(schemes=["https", "http"])])

    class Meta:
        model = Notice
        fields = ["id", "text", "link", "audience", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class TeacherNoticeSerializer(StudentNoticeSerializer):
    class Meta(StudentNoticeSerializer.Meta):
        model = TeacherNotice


class CanSelectAudience(BasePermission):
    def has_permission(self, request, view):
        rights = capabilities(request.user, view.queryset.model)
        return rights["view"] or rights["add"]


class StaffStudentNotices(StaffViewSet):
    queryset = Notice.objects.order_by("-created_at", "-pk")
    serializer_class = StudentNoticeSerializer
    search_fields = ("text", "user_national_code")
    recipient_field = "user_national_code"

    @action(detail=False, methods=["get"], permission_classes=[CanSelectAudience])
    def targets(self, request):
        result = {"olympiads": Olympiad.objects.order_by("name", "pk").values("id", "name")}
        if self.queryset.model is Notice:
            result["courses"] = Course.objects.order_by("-semester", "name", "pk").values("id", "name", "semester")
        return Response(result)

    def get_queryset(self):
        rows = super().get_queryset()
        scope = self.request.query_params.get("audience")
        if self.action != "list":
            return rows
        unnamed = Q(**{self.recipient_field + "__isnull": True}) | Q(**{self.recipient_field: ""})
        group = Q(olympiad__isnull=False)
        if self.queryset.model is Notice:
            group |= Q(course__isnull=False)
        scope_filters = {
            "broadcast": Q(show_to_all=True),
            "individual": Q(show_to_all=False) & ~unnamed,
            "group": Q(show_to_all=False) & unnamed & group,
            "unassigned": Q(show_to_all=False) & unnamed & ~group,
        }
        for field in ("course", "olympiad"):
            raw_id = self.request.query_params.get(field)
            if not raw_id:
                continue
            if field == "course" and self.queryset.model is TeacherNotice:
                raise serializers.ValidationError({"course": "برای اطلاعیهٔ استاد فقط المپیاد را انتخاب کنید."})
            try:
                pk = serializers.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(raw_id)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({field: exc.detail}) from exc
            rows = rows.filter(scope_filters["group"], **{field + "_id": pk})
        if not scope:
            return rows
        if scope not in scope_filters:
            raise serializers.ValidationError({"audience": "نوع مخاطب نامعتبر است."})
        return rows.filter(scope_filters[scope])

    def perform_create(self, serializer):
        self.audit(serializer.save(created_by=self.request.user, updated_by=self.request.user), ADDITION)

    def perform_update(self, serializer):
        self.audit(serializer.save(updated_by=self.request.user), CHANGE)


class StaffTeacherNotices(StaffStudentNotices):
    queryset = TeacherNotice.objects.order_by("-created_at", "-pk")
    serializer_class = TeacherNoticeSerializer
    recipient_field = "user_mobile_number"
    search_fields = ("text", "user_mobile_number")
