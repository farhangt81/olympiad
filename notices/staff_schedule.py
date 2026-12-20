from datetime import date

import jdatetime
from django.conf import settings
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http import Http404
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from academics.staff_choices import CourseChoicesMixin, TeacherChoicesMixin, filter_id
from academics.validation import JalaliDateField
from olympiad.staff import StaffPagination, StaffPermission, StaffSerializer, capabilities
from .calendar import occurrence, occurs_on
from .calendar_api import calendar_payload, calendar_range
from .calendar_window import calendar_window
from .models import CourseNotice, CourseNoticeColor, CourseNoticeOverride
from .series import apply_series_edit, series_version


def schedule_filters(params):
    return {key: str(filter_id(params[key], key)) for key in ("course", "olympiad") if params.get(key)}


def classic_calendar_url(window, filters, dated):
    query = dict(filters)
    if window["mode"] == "month":
        anchor = jdatetime.date.fromgregorian(date=date.fromisoformat(window["anchor"]))
        query.update(view="month", jy=anchor.year, jm=anchor.month)
    elif window["mode"] == "day":
        query.update(view="day", date=window["anchor"])
    elif dated:
        query["week"] = window["start"]
    return reverse("admin:course_notice_calendar", query=query)


@never_cache
@login_required(login_url="login")
def staff_calendar(request):
    rights = capabilities(request.user, CourseNotice)
    colors = capabilities(request.user, CourseNoticeColor)
    has_schedule = rights["view"] or rights["add"]
    if not (has_schedule or colors["view"] or colors["add"]):
        raise PermissionDenied
    window = calendar_window(request.GET, timezone.localdate(), default_mode="week")
    filters = {}
    if rights["view"]:
        try:
            filters = schedule_filters(request.GET)
        except serializers.ValidationError:
            return redirect("staff_calendar")
        classic = classic_calendar_url(window, filters, request.GET.get("date") or request.GET.get("week"))
    elif rights["add"]:
        classic = reverse("admin:notices_coursenotice_add")
    else:
        classic = reverse("admin:notices_coursenoticecolor_changelist" if colors["view"] else "admin:notices_coursenoticecolor_add")
    if not settings.REACT_PORTAL_ENABLED or not settings.REACT_STAFF_CALENDAR_ENABLED:
        return redirect(classic)
    config = {"window": window, "filters": filters, "permissions": rights, "url": reverse("staff-schedule-list"),
              "csrf": get_token(request), "classic": classic, "colorPermissions": colors,
              "colorsUrl": reverse("staff-calendar-color-list")}
    return render(request, "portal.html", {"schedule": config, "classic_url": classic})


class ScheduleConflict(APIException):
    status_code = 409
    default_detail = "این جلسه تغییر کرده است. تقویم را تازه کنید و دوباره ویرایش کنید."


class ClassFields(StaffSerializer):
    number_of_period = serializers.IntegerField(min_value=1, max_value=32767)
    topic = serializers.CharField(allow_blank=True, max_length=200)
    course_link = serializers.URLField(allow_blank=True, max_length=200)

    class Meta:
        model = CourseNotice
        fields = ["topic", "starts_at", "ends_at", "teacher", "number_of_period", "course_link"]

    def validate(self, attrs):
        if attrs["ends_at"] <= attrs["starts_at"]:
            raise serializers.ValidationError({"ends_at": "زمان پایان باید بعد از شروع باشد."})
        if attrs["course_link"] and not attrs["course_link"].lower().startswith(("https://", "http://")):
            raise serializers.ValidationError({"course_link": "لینک کلاس باید با http یا https آغاز شود."})
        subject = self.context.get("olympiad_id") or getattr(attrs.get("olympiad"), "pk", None)
        teacher = attrs["teacher"]
        legacy_assignment = self.instance and (subject, teacher.pk) == (self.instance.olympiad_id, self.instance.teacher_id)
        same_teacher = teacher.pk == self.context.get("current_teacher_id") or legacy_assignment
        if subject and teacher.olympiad_id != subject and not same_teacher:
            raise serializers.ValidationError({"teacher": "استاد باید در المپیاد انتخاب‌شده تدریس کند."})
        return attrs


class SeriesFields(ClassFields):
    start_date_jalali = JalaliDateField(source="start_date")
    repeat_until_jalali = JalaliDateField(source="repeat_until", required=False, allow_null=True)

    class Meta(ClassFields.Meta):
        fields = [*ClassFields.Meta.fields, "course", "olympiad", "start_date_jalali", "repeat_weekly", "repeat_until_jalali"]
        extra_kwargs = {"course": {"required": True, "allow_null": False}}

    def validate(self, attrs):
        attrs = super().validate(attrs)
        weekly, until = attrs.get("repeat_weekly", False), attrs.get("repeat_until")
        open_ended = self.instance and self.instance.repeat_weekly and self.instance.repeat_until is None
        if weekly and ((not until and not open_ended) or (until and until < attrs["start_date"])):
            raise serializers.ValidationError({"repeat_until_jalali": "پایان تکرار باید در تاریخ شروع یا پس از آن باشد."})
        if until and not weekly:
            raise serializers.ValidationError({"repeat_until_jalali": "تاریخ پایان فقط برای تکرار هفتگی است."})
        return attrs


class SeriesEditFields(SeriesFields):
    course_link = serializers.URLField(allow_blank=True, allow_null=True, max_length=200)
    version = serializers.CharField(max_length=100, write_only=True)
    repeat_weekly = serializers.BooleanField(required=True)
    repeat_until_jalali = JalaliDateField(source="repeat_until", default=None, allow_null=True)

    class Meta(SeriesFields.Meta):
        fields = [*SeriesFields.Meta.fields, "version"]
        extra_kwargs = {**SeriesFields.Meta.extra_kwargs, "olympiad": {"required": True, "allow_null": True}}

    def validate(self, attrs):
        if attrs.pop("version") != series_version(self.instance):
            raise ScheduleConflict()
        return super().validate(attrs)

    def get_fields(self):
        fields = super().get_fields()
        if self.instance and self.instance.course_id is None:
            fields["course"].allow_null = True
        return fields


class FollowingFields(SeriesEditFields):
    original_date = serializers.DateField()

    class Meta(SeriesEditFields.Meta):
        fields = [*SeriesEditFields.Meta.fields, "original_date"]


class DeleteFields(StaffSerializer):
    version = serializers.CharField(max_length=100)

    class Meta:
        model = CourseNotice
        fields = ["version"]


class OccurrenceFields(ClassFields):
    version = serializers.CharField(write_only=True, max_length=200)

    class Meta(ClassFields.Meta):
        fields = [*ClassFields.Meta.fields, "version"]


class ScheduleAction(StaffSerializer):
    action = serializers.ChoiceField(choices=["cancel", "move", "restore"])
    new_date_jalali = JalaliDateField(required=False)
    version = serializers.CharField(max_length=200)

    class Meta:
        model = CourseNotice
        fields = ["action", "new_date_jalali", "version"]

    def validate(self, attrs):
        if (attrs["action"] == "move") != ("new_date_jalali" in attrs):
            raise serializers.ValidationError({"new_date_jalali": "تاریخ جدید فقط برای جابه‌جایی الزامی است."})
        return attrs


class CanChangeSchedule(BasePermission):
    def has_permission(self, request, view):
        return capabilities(request.user, CourseNotice)["change"]


@method_decorator(never_cache, name="dispatch")
class StaffSchedule(CourseChoicesMixin, TeacherChoicesMixin, viewsets.GenericViewSet):
    queryset = CourseNotice.objects.all()
    lookup_value_regex = r"[0-9]{1,19}"
    serializer_class = SeriesFields
    permission_classes = [StaffPermission]
    pagination_class = StaffPagination
    authentication_classes = [SessionAuthentication]
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]

    def list(self, request):
        start, end = calendar_range(request.query_params)
        filters = schedule_filters(request.query_params)
        series = self.get_queryset().filter(**{key + "_id": value for key, value in filters.items()})
        return Response(calendar_payload(series, start, end, staff=True,
                                         include_cancelled=request.query_params.get("include_cancelled") == "1"))

    @transaction.atomic
    def create(self, request):
        form = SeriesFields(data=request.data)
        form.is_valid(raise_exception=True)
        series = form.save(created_by=request.user, updated_by=request.user)
        LogEntry.objects.log_actions(request.user.pk, [series], ADDITION)
        return Response({"seriesId": series.pk, "date": series.start_date}, status=201)

    def retrieve(self, request, pk):
        series = self.get_object()
        return Response({**SeriesFields(series).data, "teacher_name": series.teacher.name,
                         "version": series_version(series)})

    def locked_series(self, pk):
        # Acquire a write lock before reading related changes, including on SQLite.
        if not self.queryset.filter(pk=pk).update(updated_at=F("updated_at")):
            raise Http404
        return self.get_object()

    def save_series(self, request, pk, *, following=False):
        series = self.locked_series(pk)
        form_class = FollowingFields if following else SeriesEditFields
        form = form_class(series, data=request.data)
        form.is_valid(raise_exception=True)
        values = dict(form.validated_data)
        cut = values.pop("original_date", None)
        if cut is not None:
            if not occurs_on(series, cut):
                raise ScheduleConflict()
            if values["start_date"] != cut:
                raise serializers.ValidationError({"start_date_jalali": "آغاز این بخش باید تاریخ اصلی جلسهٔ انتخاب‌شده باشد."})
        target = apply_series_edit(series, values, request.user, cut=cut)
        return Response({"seriesId": target.pk, "date": target.start_date})

    @transaction.atomic
    def update(self, request, pk):
        return self.save_series(request, pk)

    @action(detail=True, methods=["post"], permission_classes=[CanChangeSchedule])
    @transaction.atomic
    def following(self, request, pk):
        return self.save_series(request, pk, following=True)

    @transaction.atomic
    def destroy(self, request, pk):
        form = DeleteFields(data=request.data)
        form.is_valid(raise_exception=True)
        series = self.locked_series(pk)
        if form.validated_data["version"] != series_version(series):
            raise ScheduleConflict()
        LogEntry.objects.log_actions(request.user.pk, [series], DELETION)
        series.delete()
        return Response(status=204)

    def locked_occurrence(self, pk, original_date):
        try:
            original = date.fromisoformat(original_date)
        except ValueError:
            raise Http404
        series = self.locked_series(pk)
        move = series.moves.select_for_update().filter(original_date=original).first()
        cancellation = None
        change = move
        if not move:
            if not occurs_on(series, original):
                raise ScheduleConflict()
            cancellation = series.exceptions.select_for_update().filter(date=original).first()
            change = series.overrides.select_for_update().filter(date=original).first()
        current = occurrence(series, original, move.new_date if move else original, change, cancellation=cancellation)
        return series, change, current

    @action(detail=True, methods=["put"], permission_classes=[CanChangeSchedule],
            url_path=r"occurrences/(?P<original_date>[0-9]{4}-[0-9]{2}-[0-9]{2})")
    @transaction.atomic
    def edit_occurrence(self, request, pk, original_date):
        series, change, current = self.locked_occurrence(pk, original_date)
        if current.cancelled:
            raise ScheduleConflict()
        original = current.original_date
        form = OccurrenceFields(data=request.data, context={"current_teacher_id": current.teacher.pk,
                                                            "olympiad_id": series.olympiad_id})
        form.is_valid(raise_exception=True)
        values = dict(form.validated_data)
        if values.pop("version") != current.version:
            raise ScheduleConflict()
        if not values["topic"] and series.topic:
            raise serializers.ValidationError({"topic": "مبحث این جلسه را وارد کنید."})
        if change is None:
            change = CourseNoticeOverride(series=series, date=original, created_by=request.user)
        for key, value in values.items():
            setattr(change, key, value)
        change.updated_by = request.user
        try:
            with transaction.atomic():
                change.save()
        except IntegrityError:
            if not current.has_override and series.overrides.filter(date=original).exists():
                raise ScheduleConflict()
            raise
        LogEntry.objects.log_actions(request.user.pk, [series], CHANGE, change_message=f"ویرایش جلسه {original}")
        return Response(status=204)

    @edit_occurrence.mapping.post
    @transaction.atomic
    def change_schedule(self, request, pk, original_date):
        form = ScheduleAction(data=request.data)
        form.is_valid(raise_exception=True)
        series, _, current = self.locked_occurrence(pk, original_date)
        command = form.validated_data["action"]
        if current.version != form.validated_data["version"]:
            raise ScheduleConflict()

        original = current.original_date
        destination = original
        actor = request.user
        if command == "restore":
            if not (current.is_moved or current.cancelled) or not occurs_on(series, original):
                raise ScheduleConflict()
            series.moves.filter(original_date=original).delete()
            series.exceptions.filter(date=original).delete()
            # Match the classic restore: resume the series defaults on its original date.
            series.overrides.filter(date=original).delete()
            # Once the child rows disappear, an old unmodified occurrence token must stay stale.
            series.updated_by = actor
            series.save(update_fields=["updated_at", "updated_by"])
            message = f"بازگردانی جلسه از {current.occ_date} به {original}"
        else:
            if current.cancelled:
                raise ScheduleConflict()
            if command == "move":
                destination = form.validated_data["new_date_jalali"]
                occupied = series.moves.filter(new_date=destination).exclude(original_date=original)
                if destination == current.occ_date or occurs_on(series, destination) or occupied.exists():
                    raise serializers.ValidationError({"new_date_jalali": "تاریخ دیگری برای این جلسه انتخاب کنید."})
                snapshot = {field: getattr(current, field) for field in ClassFields.Meta.fields}
                changes = {**snapshot, "new_date": destination, "updated_by": actor}
                series.moves.update_or_create(original_date=original, defaults=changes,
                                              create_defaults={**changes, "created_by": actor})
                message = f"جابه‌جایی جلسه {original} از {current.occ_date} به {destination}"
            else:
                series.moves.filter(original_date=original).delete()
                message = f"لغو جلسه {original} در تاریخ {current.occ_date}"
            series.exceptions.update_or_create(date=original, defaults={"updated_by": actor},
                                               create_defaults={"created_by": actor, "updated_by": actor})
            series.overrides.filter(date=original).delete()

        LogEntry.objects.log_actions(actor.pk, [series], CHANGE, change_message=message)
        return Response({"seriesId": series.pk, "originalDate": original, "date": destination})
