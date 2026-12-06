from contextlib import ExitStack, contextmanager

from django.contrib.admin.models import ADDITION, CHANGE
from django.core.exceptions import SuspiciousFileOperation
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from accounts.autocomplete import teacher_choices
from olympiad.staff import StaffChoicePermission, StaffSerializer, StaffViewSet
from .models import Course, ImportantFile, Olympiad, Session
from .storage import STORAGE_ERRORS, discard_new_file
from .validation import format_jalali_date, parse_jalali_date


class JalaliDateField(serializers.Field):
    def to_internal_value(self, value):
        try:
            return parse_jalali_date(str(value))
        except (ValueError, OverflowError) as exc:
            raise serializers.ValidationError("تاریخ شمسی معتبر وارد کنید (مثال: ۱۴۰۴/۰۷/۰۱).") from exc

    def to_representation(self, value):
        return format_jalali_date(value)


class MaterialSerializer(StaffSerializer):
    def matching_records(self, attrs):
        keys = ("course", "olympiad", self.order_field)
        scope = {k: attrs.get(k, getattr(self.instance, k, None)) for k in keys}
        return self.Meta.model.objects.filter(**scope).exclude(pk=getattr(self.instance, "pk", None))

    def validate(self, attrs):
        # Serialize writes to an ordering scope before starting remote uploads.
        course = attrs.get("course") or self.instance.course
        if not Course.objects.select_for_update().filter(pk=course.pk).exists():
            raise serializers.ValidationError({"course": "کلاس انتخاب‌شده دیگر موجود نیست."})
        if self.matching_records(attrs).exists():
            raise self.order_error()
        return attrs

    def order_error(self):
        return serializers.ValidationError({self.order_field: "این شماره برای کلاس و المپیاد انتخاب‌شده ثبت شده است."})


class ImportantFileSerializer(MaterialSerializer):
    order_field = "number_of_file"

    class Meta:
        model = ImportantFile
        fields = ["id", "course", "olympiad", "number_of_file", "title", "file"]
        validators = []  # Conditional order constraints are checked against the effective PATCH values.


class SessionSerializer(MaterialSerializer):
    order_field = "number_of_session"
    date = serializers.DateField(required=False)
    date_jalali = JalaliDateField(source="date", required=False)
    teacher_name = serializers.CharField(source="teacher.name", read_only=True)

    class Meta:
        model = Session
        fields = ["id", "course", "olympiad", "number_of_session", "title", "section", "topic", "teacher",
                  "teacher_name", "date", "date_jalali", "video_status", "lecture_note", "practice",
                  "lecture_note_not_exist", "practice_not_exist"]
        validators = []

    def validate(self, attrs):
        if "date" in self.initial_data and "date_jalali" in self.initial_data:
            raise serializers.ValidationError({"date_jalali": "فقط یکی از دو تاریخ را ارسال کنید."})
        if not self.instance and "date" not in attrs:
            raise serializers.ValidationError({"date_jalali": "تاریخ جلسه الزامی است."})
        if "date" in attrs:
            try:
                format_jalali_date(attrs["date"])
            except (ValueError, OverflowError) as exc:
                raise serializers.ValidationError({"date": "تاریخ خارج از دامنهٔ تقویم است."}) from exc
        teacher = attrs.get("teacher") or getattr(self.instance, "teacher", None)
        subject = attrs.get("olympiad", getattr(self.instance, "olympiad", None))
        if ("teacher" in attrs or "olympiad" in attrs) and subject and teacher.olympiad_id != subject.pk:
            raise serializers.ValidationError({"teacher": "استاد باید در المپیاد انتخاب‌شده تدریس کند."})
        for name in ("lecture_note", "practice"):
            flag = name + "_not_exist"
            if attrs.get(name) and flag not in attrs:
                attrs[flag] = False
            if (name in attrs or flag in attrs) and attrs.get(flag, getattr(self.instance, flag, False)):
                if attrs.get(name, getattr(self.instance, name, None)):
                    raise serializers.ValidationError({name: "برای انتخاب وضعیت «ندارد»، فایل را بردارید."})
        return super().validate(attrs)


class UploadUnavailable(APIException):
    status_code = 503
    default_detail = "بارگذاری تکمیل نشد. دوباره تلاش کنید."


def filter_id(raw_value, field):
    try:
        return serializers.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(raw_value)
    except serializers.ValidationError as exc:
        raise serializers.ValidationError({field: exc.detail}) from exc


class StaffMaterials(StaffViewSet):
    parser_classes = [JSONParser, MultiPartParser]
    search_fields = ("title", "course__name", "olympiad__name")

    @action(detail=False, methods=["get"], permission_classes=[StaffChoicePermission])
    def choices(self, request):
        return Response({
            "courses": Course.objects.order_by("-semester", "name", "pk").values("id", "name", "semester"),
            "olympiads": Olympiad.objects.order_by("name", "pk").values("id", "name"),
        })

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action == "list":
            for key in ("course", "olympiad"):
                raw = self.request.query_params.get(key)
                if raw:
                    rows = rows.filter(**{key + "_id": filter_id(raw, key)})
        return rows

    @contextmanager
    def upload_transaction(self):
        # StaffViewSet commits its database transaction before returning.
        with ExitStack() as cleanup:
            self.upload_cleanup = cleanup
            yield
            cleanup.pop_all()

    def create(self, request, *args, **kwargs):
        with self.upload_transaction():
            return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        with self.upload_transaction():
            return super().update(request, *args, **kwargs)

    def save_record(self, serializer, creating):
        model = serializer.Meta.model
        fields = {"updated_by": self.request.user}
        if creating:
            fields["created_by"] = self.request.user
        for key in self.file_fields:
            upload = serializer.validated_data.get(key)
            if upload is None:
                continue
            field = model._meta.get_field(key)
            try:
                path = field.generate_filename(serializer.instance, upload.name)
                stored = field.storage.save(path, upload, max_length=field.max_length)
            except SuspiciousFileOperation as exc:
                raise serializers.ValidationError({key: "نام فایل معتبر و کوتاه‌تری انتخاب کنید."}) from exc
            except STORAGE_ERRORS as exc:
                raise UploadUnavailable() from exc
            self.upload_cleanup.callback(discard_new_file, field.storage, stored)
            fields[key] = stored
        try:
            with transaction.atomic():
                obj = serializer.save(**fields)
        except IntegrityError as exc:
            if serializer.matching_records(serializer.validated_data).exists():
                raise serializer.order_error() from exc
            raise
        self.audit(obj, ADDITION if creating else CHANGE)

    def perform_create(self, serializer):
        self.save_record(serializer, creating=True)

    def perform_update(self, serializer):
        self.save_record(serializer, creating=False)


class StaffImportantFiles(StaffMaterials):
    queryset = ImportantFile.objects.order_by("course_id", "olympiad_id", "number_of_file", "pk")
    serializer_class = ImportantFileSerializer
    file_fields = ("file",)


class StaffSessions(StaffMaterials):
    queryset = Session.objects.order_by("-date", "number_of_session", "pk")
    serializer_class = SessionSerializer
    file_fields = ("lecture_note", "practice")
    search_fields = (*StaffMaterials.search_fields, "teacher__name", "topic", "section")

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action in ("list", "retrieve"):
            rows = rows.select_related("teacher")
        if self.action == "list":
            params = self.request.query_params
            if params.get("video_status"):
                rows = rows.filter(video_status=params["video_status"])
            for name in self.file_fields:
                if params.get(name):
                    missing = Q(**{name: ""}) | Q(**{name + "__isnull": True})
                    if params[name] == "missing":
                        rows = rows.filter(missing)
                    elif params[name] == "available":
                        rows = rows.exclude(missing)
                    else:
                        raise serializers.ValidationError({name: "فیلتر نامعتبر است."})
        return rows

    @action(detail=False, methods=["get"], permission_classes=[StaffChoicePermission])
    def teachers(self, request):
        subject = request.query_params.get("olympiad")
        if subject:
            subject = filter_id(subject, "olympiad")
        rows = teacher_choices(subject, request.query_params.get("search"))
        return self.get_paginated_response(self.paginate_queryset(rows.values("id", "name")))
