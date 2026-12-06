from django.contrib import admin
from .models import Notice, TeacherNotice, CourseNotice
from django.urls import path, reverse
from datetime import time
from django.template.response import TemplateResponse
from django.utils import timezone
from urllib.parse import urlencode
from django import forms
import jdatetime
from datetime import timedelta
from django.db import models
from .models import CourseNoticeColor
from django.utils.html import format_html
from academics.models import Olympiad, Course
from .models import CourseNoticeException, CourseNoticeOverride, CourseNoticeMove
from base_models.admin import UserTrackedAdminMixin
from accounts.models import Teacher
from dal import autocomplete
from .forms import OccurrenceForm

PERSIAN_MONTHS = {
    1: "فروردین", 2: "اردیبهشت", 3: "خرداد", 4: "تیر",
    5: "مرداد", 6: "شهریور", 7: "مهر", 8: "آبان",
    9: "آذر", 10: "دی", 11: "بهمن", 12: "اسفند",
}

def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute

def layout_day_events(objs, day_start_min, day_end_min):
    """
    Google-Calendar-like layout:
    - assign each event a column index (col)
    - compute how many columns exist in its overlap group (cols)
    - return list of dicts with top/height/left/width in percentages
    """
    # clamp + prepare
    events = []
    for obj in objs:
        s = max(_minutes(obj.starts_at), day_start_min)
        e = min(_minutes(obj.ends_at), day_end_min)
        if e <= s:
            continue
        events.append({"obj": obj, "s": s, "e": e})

    # sort by start then longer first (like calendar)
    events.sort(key=lambda x: (x["s"], -(x["e"] - x["s"])))

    laid = []
    active = []  # list of events currently overlapping (with their assigned column)
    group = []   # events in current overlap cluster
    group_max_cols = 0

    def flush_group():
        nonlocal group, group_max_cols, laid
        if not group:
            return
        # set cols for all events in group
        for ev in group:
            ev["cols"] = group_max_cols
            laid.append(ev)
        group = []
        group_max_cols = 0

    for ev in events:
        # remove inactive from active list
        active = [a for a in active if a["e"] > ev["s"]]

        # if no active, previous overlap group ended => flush
        if not active:
            flush_group()

        # choose smallest free column index
        used_cols = {a["col"] for a in active}
        col = 0
        while col in used_cols:
            col += 1
        ev["col"] = col

        # add to active and group
        active.append(ev)
        group.append(ev)

        # update max columns in this group
        group_max_cols = max(group_max_cols, len({a["col"] for a in active}))

    # flush last group
    flush_group()

    return laid

# Register your models here.
@admin.register(Notice)
class noticeAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    list_display = ("id", "text", "show_to_all", "course", "olympiad", "user_national_code", "shamsi_created_at", "shamsi_updated_at", "updated_by")
    list_display_links = ("id", "text")
    list_filter = ("show_to_all", "course", "olympiad")
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    search_fields = ("text", "user_national_code")

@admin.register(TeacherNotice)
class teacherNoticeAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    list_display = ("id", "text", "show_to_all", "olympiad", "user_mobile_number", "shamsi_created_at")
    list_display_links = ("id", "text")
    list_filter = ("show_to_all", "olympiad")
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    search_fields = ("text", "user_mobile_number")

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

class CourseNoticeAdminForm(forms.ModelForm):
    start_date_jalali = forms.CharField(
        required=True,
        label="تاریخ شروع (شمسی)",
        help_text="مثال: 1404/07/01"
    )
    repeat_until_jalali = forms.CharField(
        required=False,
        label="تکرار تا تاریخ (شمسی)",
        help_text="مثال: 1404/10/30"
    )

    class Meta:
        model = CourseNotice
        fields = "__all__"

        widgets = { # add this to server
            "teacher": autocomplete.ModelSelect2(
                url="teacher-autocomplete",
                forward=["olympiad"],
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Allow all teachers for validation
        self.fields["teacher"].queryset = Teacher.objects.all()

        # فیلدهای اصلی مدل را hidden کن (ولی در فرم وجود داشته باشند)
        if "start_date" in self.fields:
            self.fields["start_date"].required = False
            self.fields["start_date"].widget = forms.HiddenInput()

        if "repeat_until" in self.fields:
            self.fields["repeat_until"].required = False
            self.fields["repeat_until"].widget = forms.HiddenInput()

        # initial on edit
        if self.instance.pk and self.instance.start_date:
            j = jdatetime.date.fromgregorian(date=self.instance.start_date)
            self.fields["start_date_jalali"].initial = j.strftime("%Y/%m/%d")

        if self.instance.pk and self.instance.repeat_until:
            j = jdatetime.date.fromgregorian(date=self.instance.repeat_until)
            self.fields["repeat_until_jalali"].initial = j.strftime("%Y/%m/%d")

    def _parse_jalali(self, val: str):
        val = (val or "").strip().translate(PERSIAN_DIGITS)
        y, m, d = map(int, val.split("/"))
        return jdatetime.date(y, m, d).togregorian()

    def clean_start_date_jalali(self):
        try:
            return self._parse_jalali(self.cleaned_data.get("start_date_jalali"))
        except Exception:
            raise forms.ValidationError("فرمت تاریخ شروع شمسی صحیح نیست (مثال: 1404/07/01)")

    def clean_repeat_until_jalali(self):
        val = (self.cleaned_data.get("repeat_until_jalali") or "").strip()
        if not val:
            return None
        try:
            return self._parse_jalali(val)
        except Exception:
            raise forms.ValidationError("فرمت تاریخ پایان شمسی صحیح نیست (مثال: 1404/10/30)")

    def clean(self):
        cleaned = super().clean()

        # ✅ این‌ها الان gregorian هستند چون clean_* اجرا شده
        cleaned["start_date"] = cleaned.get("start_date_jalali")
        cleaned["repeat_until"] = cleaned.get("repeat_until_jalali")

        if cleaned.get("repeat_weekly") and not cleaned.get("repeat_until"):
            self.add_error("repeat_until_jalali", "برای تکرار هفتگی باید تاریخ پایان مشخص شود")

        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)

        # ✅ درست: از start_date و repeat_until استفاده کن
        obj.start_date = self.cleaned_data.get("start_date")
        obj.repeat_until = self.cleaned_data.get("repeat_until")

        if commit:
            obj.save()
            self.save_m2m()
        return obj

@admin.register(CourseNotice)
class cousreNoticeAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    form = CourseNoticeAdminForm
    list_display = ("id", "__str__", "shamsi_start_date", "starts_at", "ends_at", "teacher", "shamsi_created_at", "shamsi_updated_at")
    list_display_links = ("id", "__str__")
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    list_filter = ("course", "olympiad")

    search_fields = (
        "id",
        "topic",
        "teacher__name",
        "course__name",
        "olympiad__name",
    )

    fieldsets = (
        ("اطلاعات کلاس", {
            "fields": ("course", "olympiad", "topic", "teacher", "number_of_period", "course_link")
        }),
        ("زمان جلسه", {
            "fields": ("start_date_jalali", "starts_at", "ends_at")
        }),
        ("تکرار", {
            "fields": ("repeat_weekly", "repeat_until_jalali"),
            "description": "اگر تکرار هفتگی فعال است، تاریخ پایان را به شمسی وارد کنید."
        }),
        ("سیستم", {
            "fields": ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
        }),
    )

    change_list_template = "admin/course_notice_changelist.html"

    def get_urls(self):
        urls = super().get_urls()
        return [
            path("calendar/", self.admin_site.admin_view(self.calendar_view), name="course_notice_calendar"),
            path("occurrence/", self.admin_site.admin_view(self.occurrence_view), name="course_notice_occurrence"),
        ] + urls

    def occurrence_view(self, request):
        """
        Occurrence editor (Google Calendar style) for one generated occurrence of a CourseNotice series.

        Supports:
        - edit_this (override OR move snapshot if moved)
        - delete_this (normal OR moved -> restore original)
        - edit_following (split)
        - move_this (change date only for this occurrence)
        - edit_all / delete_series shortcuts

        GET params:
        series=<CourseNotice.id>
        date=YYYY-MM-DD   (can be natural occurrence date OR moved-to date)
        + view/week/jy/jm/course/olympiad... preserved in back_url
        """
        from datetime import timedelta
        from urllib.parse import urlencode

        from django.contrib import messages
        from django.db import transaction
        from django.shortcuts import redirect
        from django.template.response import TemplateResponse
        from django.urls import reverse
        from django.utils import timezone

        import jdatetime

        from .models import CourseNotice, CourseNoticeException, CourseNoticeOverride, CourseNoticeMove

        # ---------------- helpers ----------------
        PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

        def parse_date_ymd(s: str):
            return timezone.datetime.strptime(s, "%Y-%m-%d").date()

        def parse_jalali_ymd(s: str):
            s = (s or "").strip().translate(PERSIAN_DIGITS)
            y, m, d = map(int, s.split("/"))
            return jdatetime.date(y, m, d).togregorian()

        def shamsi_str(gdate):
            if not gdate:
                return "-"
            j = jdatetime.date.fromgregorian(date=gdate)
            return j.strftime("%Y/%m/%d")

        def occurs_on(series: CourseNotice, occ_date):
            """True if occ_date is a natural occurrence date for this series."""
            if not series.repeat_weekly:
                return series.start_date == occ_date
            if occ_date < series.start_date:
                return False
            if series.repeat_until and occ_date > series.repeat_until:
                return False
            return ((occ_date - series.start_date).days % 7) == 0

        def merged_values(series, ov_like):
            """Effective values shown in the form (ov_like can be Override OR Move)."""
            return {
                "topic": (ov_like.topic if (ov_like and getattr(ov_like, "topic", None)) else series.topic),
                "starts_at": (ov_like.starts_at if (ov_like and getattr(ov_like, "starts_at", None)) else series.starts_at),
                "ends_at": (ov_like.ends_at if (ov_like and getattr(ov_like, "ends_at", None)) else series.ends_at),
                "teacher": (
                    ov_like.teacher if (ov_like and getattr(ov_like, "teacher", None)) else series.teacher
                ),
                "number_of_period": (
                    ov_like.number_of_period
                    if (ov_like and getattr(ov_like, "number_of_period", None) is not None)
                    else series.number_of_period
                ),
                "course_link": (ov_like.course_link if (ov_like and getattr(ov_like, "course_link", None) is not None) else series.course_link)
            }

        # ---------------- read params ----------------
        series_id = (request.GET.get("series") or "").strip()
        date_str = (request.GET.get("date") or "").strip()

        if not series_id or not date_str:
            return TemplateResponse(
                request,
                "admin/course_notice_occurrence.html",
                dict(self.admin_site.each_context(request), title="خطا", error="پارامترهای series و date الزامی هستند."),
                status=400,
            )

        try:
            occ_date = parse_date_ymd(date_str)
        except Exception:
            return TemplateResponse(
                request,
                "admin/course_notice_occurrence.html",
                dict(self.admin_site.each_context(request), title="خطا", error="فرمت تاریخ صحیح نیست. مثال: 2026-01-27"),
                status=400,
            )

        try:
            series = CourseNotice.objects.select_related("course", "olympiad").get(pk=series_id)
        except CourseNotice.DoesNotExist:
            return TemplateResponse(
                request,
                "admin/course_notice_occurrence.html",
                dict(self.admin_site.each_context(request), title="خطا", error="سری پیدا نشد."),
                status=404,
            )

        # ---------------- moved occurrence detection ----------------
        # If user opened a moved-to date, we treat it as valid occurrence too.
        move_on_this_date = CourseNoticeMove.objects.filter(series=series, new_date=occ_date).first()

        # source_date = original occurrence date inside series timeline
        source_date = move_on_this_date.original_date if move_on_this_date else occ_date

        # Validate: accept natural OR moved-to
        if (not occurs_on(series, occ_date)) and (not move_on_this_date):
            return TemplateResponse(
                request,
                "admin/course_notice_occurrence.html",
                dict(self.admin_site.each_context(request), title="خطا", error="این تاریخ جزو جلسات این سری نیست."),
                status=400,
            )

        # Back to calendar URL (preserve filters/view)
        # Use your calendar URL name:
        back_url = reverse("admin:course_notice_calendar") + "?" + request.GET.urlencode()

        # Series change/delete URLs (pass as URLs, not names, to avoid NoReverseMatch)
        series_change_url = reverse(
            "admin:%s_%s_change" % (CourseNotice._meta.app_label, CourseNotice._meta.model_name),
            args=[series.id],
        )
        series_delete_url = reverse(
            "admin:%s_%s_delete" % (CourseNotice._meta.app_label, CourseNotice._meta.model_name),
            args=[series.id],
        )

        # Exception/Override belong to SOURCE date (original), not moved-to date
        is_exception = CourseNoticeException.objects.filter(series=series, date=source_date).exists()
        override = CourseNoticeOverride.objects.filter(series=series, date=source_date).first()

        is_moved = bool(move_on_this_date)

        # This is a real deletion only if exception exists AND not moved
        is_deleted = (is_exception and not is_moved)

        # Values shown: if moved, show move snapshot; else override; else series
        ov_like = move_on_this_date if move_on_this_date else override
        merged = merged_values(series, ov_like)

        form = OccurrenceForm(
            initial={
                "topic": merged["topic"],
                "teacher": merged["teacher"],
                "starts_at": merged["starts_at"],
                "ends_at": merged["ends_at"],
                "number_of_period": merged["number_of_period"],
                "olympiad": series.olympiad_id,
                "course_link": merged["course_link"],
            },
        )

        # Helper to render same page with status (e.g. validation errors)
        def render_page(status=200):
            ctx = dict(
                self.admin_site.each_context(request),
                title="جلسه‌ی کلاس",
                series=series,

                form=form,

                # display date
                occ_date=occ_date,
                occ_date_shamsi=shamsi_str(occ_date),

                # series info
                repeat_until_shamsi=shamsi_str(series.repeat_until) if series.repeat_until else "-",

                # state
                is_moved=is_moved,
                is_deleted=is_deleted,
                has_override=bool(override),
                moved_from_date=source_date if move_on_this_date else None,
                moved_from_date_shamsi=shamsi_str(source_date) if move_on_this_date else None,

                merged=merged,

                # urls
                back_url=back_url,
                series_change_url=series_change_url,
                series_delete_url=series_delete_url,
            )
            return TemplateResponse(request, "admin/course_notice_occurrence.html", ctx, status=status)

        # ---------------- handle POST ----------------
        if request.method == "POST":
            action = (request.POST.get("action") or "").strip()
            user = request.user

            def read_str(name):
                return (request.POST.get(name) or "").strip()

            def read_int(name, default=None):
                raw = (request.POST.get(name) or "").strip()
                if raw == "":
                    return default
                try:
                    return int(raw)
                except Exception:
                    return default

            def read_time(name):
                raw = (request.POST.get(name) or "").strip()
                if not raw:
                    return None
                try:
                    return timezone.datetime.strptime(raw, "%H:%M").time()
                except Exception:
                    return None

            form = OccurrenceForm(
                request.POST)

            if not form.is_valid():
                messages.error(request, "اطلاعات فرم صحیح نیست.")
                return render_page(status=400)

            data = form.cleaned_data

            new_topic = data["topic"]
            new_teacher = data["teacher"]
            new_starts_at = data["starts_at"]
            new_ends_at = data["ends_at"]
            new_periods = data["number_of_period"]
            new_course_link = data["course_link"]

            # validate time range for edit actions
            if action in ("edit_this", "edit_following", "move_this"):
                if new_starts_at and new_ends_at and new_ends_at <= new_starts_at:
                    messages.error(request, "زمان پایان باید بعد از زمان شروع باشد.")
                    return render_page(status=400)

            # -------- delete only this occurrence --------
            if action == "delete_this":
                with transaction.atomic():
                    if move_on_this_date:
                        # deleting moved copy => remove move and restore original occurrence
                        CourseNoticeMove.objects.filter(series=series, new_date=occ_date).delete()
                        CourseNoticeException.objects.filter(series=series, date=source_date).delete()
                        CourseNoticeOverride.objects.filter(series=series, date=source_date).delete()
                        messages.success(request, "جلسه‌ی جابجا شده حذف شد و جلسه‌ی اصلی به تاریخ اولیه برگشت.")
                    else:
                        exc, created = CourseNoticeException.objects.get_or_create(series=series, date=occ_date)
                        self.stamp_user(exc, user, creating=created)
                        exc.save()
                        CourseNoticeOverride.objects.filter(series=series, date=occ_date).delete()
                        messages.success(request, "این جلسه حذف شد (فقط همین تاریخ).")
                return redirect(back_url)

            # -------- edit only this occurrence --------
            if action == "edit_this":
                with transaction.atomic():
                    if move_on_this_date:
                        # ensure original remains hidden
                        exc, created_exc = CourseNoticeException.objects.get_or_create(series=series, date=source_date)
                        self.stamp_user(exc, user, creating=created_exc)
                        exc.save()

                        mv = move_on_this_date
                        mv.topic = new_topic or series.topic
                        mv.teacher = new_teacher or series.teacher
                        mv.starts_at = new_starts_at or series.starts_at
                        mv.ends_at = new_ends_at or series.ends_at
                        mv.number_of_period = new_periods if new_periods is not None else series.number_of_period
                        mv.course_link = new_course_link
                        self.stamp_user(mv, user, creating=False)
                        mv.save()

                        messages.success(request, "این جلسه (جابجا شده) ویرایش شد.")
                    else:
                        # un-cancel if it was cancelled
                        CourseNoticeException.objects.filter(series=series, date=occ_date).delete()

                        ov, created_ov = CourseNoticeOverride.objects.get_or_create(series=series, date=occ_date)
                        ov.topic = new_topic or series.topic
                        ov.teacher = new_teacher or series.teacher
                        ov.starts_at = new_starts_at or series.starts_at
                        ov.ends_at = new_ends_at or series.ends_at
                        ov.number_of_period = new_periods if new_periods is not None else series.number_of_period
                        ov.course_link = new_course_link
                        self.stamp_user(ov, user, creating=created_ov)
                        ov.save()

                        messages.success(request, "این جلسه ویرایش شد (فقط همین تاریخ).")
                return redirect(back_url)

            # -------- move only this occurrence date --------
            if action == "move_this":
                new_date_jalali = read_str("new_date_jalali")
                if not new_date_jalali:
                    messages.error(request, "تاریخ جدید (شمسی) را وارد کنید.")
                    return render_page(status=400)
                try:
                    parsed_new_date = parse_jalali_ymd(new_date_jalali)
                except Exception:
                    messages.error(request, "فرمت تاریخ جدید شمسی صحیح نیست. مثال: 1404/08/10")
                    return render_page(status=400)

                # moving to same date
                if parsed_new_date == occ_date:
                    messages.error(request, "تاریخ جدید با تاریخ فعلی یکی است.")
                    return render_page(status=400)

                # prevent moving onto a natural occurrence date of same series
                if occurs_on(series, parsed_new_date):
                    messages.error(request, "این سری در این تاریخ به صورت عادی هم جلسه دارد. تاریخ دیگری انتخاب کنید.")
                    return render_page(status=400)

                with transaction.atomic():
                    # original occurrence date inside series timeline is source_date
                    original_date = source_date

                    # hide original
                    exc, created_exc = CourseNoticeException.objects.get_or_create(series=series, date=original_date)
                    self.stamp_user(exc, user, creating=created_exc)
                    exc.save()

                    # remove override on original date (move row holds snapshot)
                    CourseNoticeOverride.objects.filter(series=series, date=original_date).delete()

                    # if this was already moved, update that move; otherwise create it
                    mv, created = CourseNoticeMove.objects.get_or_create(
                        series=series,
                        original_date=original_date,
                        defaults={"new_date": parsed_new_date},
                    )
                    if not created:
                        mv.new_date = parsed_new_date

                    # snapshot fields
                    mv.topic = new_topic or series.topic
                    mv.teacher = new_teacher or series.teacher
                    mv.starts_at = new_starts_at or series.starts_at
                    mv.ends_at = new_ends_at or series.ends_at
                    mv.number_of_period = new_periods if new_periods is not None else series.number_of_period
                    mv.course_link = new_course_link
                    self.stamp_user(mv, user, creating=created)
                    mv.save()

                    # If we moved from a moved-to date, remove the "old" move mapping that pointed to occ_date
                    # (This happens when user opens moved date and moves again.)
                    CourseNoticeMove.objects.filter(series=series, new_date=occ_date).exclude(pk=mv.pk).delete()

                messages.success(request, "تاریخ این جلسه تغییر کرد.")

                # redirect to same occurrence editor but on the NEW date (preserve view params)
                preserved = {k: v for k, v in request.GET.items() if k not in ("date",)}
                return redirect(
                    reverse("admin:course_notice_occurrence")
                    + "?"
                    + urlencode({**preserved, "date": parsed_new_date.strftime("%Y-%m-%d")})
                )

            # -------- edit this and following (split series) --------
            if action == "edit_following":
                # cannot split non-recurring => go to series edit
                if not series.repeat_weekly:
                    messages.info(request, "این سری تکراری نیست؛ ویرایش به صورت کل سری انجام می‌شود.")
                    return redirect(series_change_url)

                # Split point must be a natural occurrence date:
                # - if user opened moved-to date, we split from its ORIGINAL (source_date)
                cut_date = source_date

                if cut_date == series.start_date:
                    return redirect(series_change_url)

                old_end = series.repeat_until  # capture original end
                with transaction.atomic():
                    # end old series the day before cut
                    series.repeat_until = cut_date - timedelta(days=1)
                    self.stamp_user(series, user, creating=False)
                    series.save()

                    # new series end = original end if it existed and still >= cut
                    new_end = None
                    if old_end and old_end >= cut_date:
                        new_end = old_end

                    new_series = CourseNotice.objects.create(
                        course=series.course,
                        olympiad=series.olympiad,
                        topic=(new_topic or series.topic),
                        start_date=cut_date,
                        repeat_weekly=True,
                        repeat_until=new_end,
                        starts_at=(new_starts_at or series.starts_at),
                        ends_at=(new_ends_at or series.ends_at),
                        teacher=(new_teacher or series.teacher),
                        number_of_period=(new_periods if new_periods is not None else series.number_of_period),
                        course_link=new_course_link,
                        created_by=user,
                        updated_by=user,
                    )

                    # Move/override/exception after cut_date are not migrated (simple & safe).
                    # If you want migration later, we can add it.

                messages.success(request, "از این جلسه به بعد یک سری جدید ساخته شد و تغییرات اعمال شد.")

                preserved = {k: v for k, v in request.GET.items() if k not in ("series",)}
                return redirect(
                    reverse("admin:course_notice_occurrence")
                    + "?"
                    + urlencode({**preserved, "series": new_series.id, "date": cut_date.strftime("%Y-%m-%d")})
                )

            # -------- shortcuts --------
            if action == "edit_all":
                return redirect(series_change_url)

            if action == "delete_series":
                return redirect(series_delete_url)

            messages.error(request, "عملیات نامعتبر است.")
            return redirect(back_url)

        # ---------------- GET render ----------------
        return render_page()

    def calendar_view(self, request):
        start_hour = 0
        end_hour = 24
        day_start_min = start_hour * 60
        day_end_min = end_hour * 60
        total_minutes = day_end_min - day_start_min

        from types import SimpleNamespace
        from .models import CourseNoticeException, CourseNoticeOverride, CourseNoticeMove  # ✅ add Move
        # make sure these exist

        # ---------------- Helpers ----------------
        DAY_LABELS = {
            1: "شنبه", 2: "یکشنبه", 3: "دوشنبه", 4: "سه‌شنبه",
            5: "چهارشنبه", 6: "پنج‌شنبه", 7: "جمعه",
        }

        def model_day_num_from_date(gdate):
            py = gdate.weekday()
            return {5: 1, 6: 2, 0: 3, 1: 4, 2: 5, 3: 6, 4: 7}[py]

        def start_of_week_saturday(gdate):
            dnum = model_day_num_from_date(gdate)
            return gdate - timedelta(days=(dnum - 1))

        def shamsi_label_date(gdate):
            jdate = jdatetime.date.fromgregorian(date=gdate)
            month_fa = PERSIAN_MONTHS[jdate.month]
            return f"{jdate.day} {month_fa} {jdate.year}"

        def shamsi_title_date(gdate):
            jdate = jdatetime.date.fromgregorian(date=gdate)
            month_fa = PERSIAN_MONTHS[jdate.month]
            return f"{month_fa} {jdate.year}"

        def occurs_in_range(series, range_start, range_end):
            out = []
            if not series.repeat_weekly:
                if range_start <= series.start_date < range_end:
                    out.append(series.start_date)
                return out

            if series.start_date >= range_end:
                return out
            if series.repeat_until and series.repeat_until < range_start:
                return out

            occ = series.start_date
            if occ < range_start:
                delta_days = (range_start - occ).days
                weeks = (delta_days + 6) // 7
                occ = occ + timedelta(days=weeks * 7)

            while occ < range_end:
                if occ >= series.start_date and (not series.repeat_until or occ <= series.repeat_until):
                    out.append(occ)
                occ += timedelta(days=7)
            return out

        def build_occurrence(series, occ_date, ov):
            starts_at = ov.starts_at if (ov and ov.starts_at) else series.starts_at
            ends_at = ov.ends_at if (ov and ov.ends_at) else series.ends_at

            topic = (ov.topic if (ov and getattr(ov, "topic", None)) else series.topic)
            teacher = (ov.teacher if (ov and getattr(ov, "teacher", None)) else series.teacher)
            number_of_period = (
                ov.number_of_period
                if (ov and getattr(ov, "number_of_period", None) is not None)
                else series.number_of_period
            )

            course_link = (
                ov.course_link
                if ov and getattr(ov, "course_link", None) is not None
                else series.course_link
            )

            return SimpleNamespace(
                id=series.id,
                pk=series.pk,
                series_id=series.id,
                occ_date=occ_date,
                course=series.course,
                olympiad=series.olympiad,
                repeat_weekly=series.repeat_weekly,
                repeat_until=series.repeat_until,
                start_date=series.start_date,
                starts_at=starts_at,
                ends_at=ends_at,
                topic=topic,
                teacher=teacher,
                number_of_period=number_of_period,
                course_link=course_link,
                has_override=bool(ov),
                is_moved=False,           # ✅ new
                original_date=None,       # ✅ new
                _series=series,
            )

        # ✅ new: build moved occurrence (uses CourseNoticeMove snapshot fields)
        def build_moved_occurrence(series, mv):
            starts_at = mv.starts_at or series.starts_at
            ends_at = mv.ends_at or series.ends_at
            topic = mv.topic or series.topic
            teacher = mv.teacher or series.teacher
            number_of_period = mv.number_of_period if mv.number_of_period is not None else series.number_of_period
            course_link = mv.course_link if mv.course_link is not None else series.course_link

            return SimpleNamespace(
                id=series.id,
                pk=series.pk,
                series_id=series.id,
                occ_date=mv.new_date,     # ✅ shown on the new date
                course=series.course,
                olympiad=series.olympiad,
                repeat_weekly=series.repeat_weekly,
                repeat_until=series.repeat_until,
                start_date=series.start_date,
                starts_at=starts_at,
                ends_at=ends_at,
                topic=topic,
                teacher=teacher,
                number_of_period=number_of_period,
                course_link=course_link,
                has_override=True,        # treat moved as “special”
                is_moved=True,            # ✅ new
                original_date=mv.original_date,
                _series=series,
            )

        # ---------------- Querystring (view + filters) ----------------
        view_mode = (request.GET.get("view") or "week").strip().lower()
        if view_mode not in ("week", "day", "month"):
            view_mode = "week"

        selected_course = (request.GET.get("course") or "").strip()
        selected_olympiad = (request.GET.get("olympiad") or "").strip()

        base_params = {}
        if selected_course:
            base_params["course"] = selected_course
        if selected_olympiad:
            base_params["olympiad"] = selected_olympiad

        def build_url(params: dict, keep_filters: bool = True):
            merged = {}
            if keep_filters:
                merged.update(base_params)
            merged.update(params)
            return "?" + urlencode(merged)

        course_options = [c for c in Course.objects.all()]
        olympiad_options = [o for o in Olympiad.objects.all()]

        # ---------------- Base queryset (filters applied) ----------------
        qs = CourseNotice.objects.all()
        if selected_course:
            qs = qs.filter(course_id=selected_course)
        if selected_olympiad:
            qs = qs.filter(olympiad_id=selected_olympiad)

        colors = {(c.course, c.olympiad): c for c in CourseNoticeColor.objects.all()}

        today = timezone.localdate()
        today_gdate = today

        # ---------------- Common context (ALWAYS define urls) ----------------
        common = dict(
            self.admin_site.each_context(request),
            add_url=reverse("admin:%s_%s_add" % (CourseNotice._meta.app_label, CourseNotice._meta.model_name)),
            change_url_name="admin:%s_%s_change" % (CourseNotice._meta.app_label, CourseNotice._meta.model_name),

            view_mode=view_mode,
            course_options=course_options,
            olympiad_options=olympiad_options,
            selected_course=selected_course,
            selected_olympiad=selected_olympiad,

            week_url=build_url({"view": "week"}, keep_filters=True),
            month_url=build_url({"view": "month"}, keep_filters=True),
            day_url=build_url({"view": "day", "date": today.strftime("%Y-%m-%d")}, keep_filters=True),
        )

        # ✅ Helper: fetch exceptions/overrides/moves for a visible range (bulk)
        def fetch_exceptions_overrides_moves(series_qs, range_start, range_end):
            series_ids = list(series_qs.values_list("id", flat=True))
            if not series_ids:
                return set(), {}, {}, []

            exc = set(
                CourseNoticeException.objects.filter(
                    series_id__in=series_ids,
                    date__gte=range_start,
                    date__lt=range_end,
                ).values_list("series_id", "date")
            )

            ovs = {
                (o.series_id, o.date): o
                for o in CourseNoticeOverride.objects.filter(
                    series_id__in=series_ids,
                    date__gte=range_start,
                    date__lt=range_end,
                )
            }

            # moves: we must consider both original_date and new_date possibly in range
            moves = list(
                CourseNoticeMove.objects.filter(series_id__in=series_ids).filter(
                    models.Q(original_date__gte=range_start, original_date__lt=range_end) |
                    models.Q(new_date__gte=range_start, new_date__lt=range_end)
                )
            )
            move_by_original = {(m.series_id, m.original_date): m for m in moves}
            moved_into_range = [m for m in moves if range_start <= m.new_date < range_end]

            return exc, ovs, move_by_original, moved_into_range

        def occurrence_url(series_id, occ_date, extra_params=None):
            params = {"series": series_id, "date": occ_date.strftime("%Y-%m-%d")}
            if extra_params:
                params.update(extra_params)
            params.update(base_params)
            return reverse("admin:course_notice_occurrence") + "?" + urlencode(params)

        # ======================= MONTH VIEW =======================
        if view_mode == "month":
            jy = request.GET.get("jy")
            jm = request.GET.get("jm")

            if jy and jm:
                try:
                    jy = int(jy)
                    jm = int(jm)
                except Exception:
                    j_today = jdatetime.date.fromgregorian(date=today)
                    jy, jm = j_today.year, j_today.month
            else:
                j_today = jdatetime.date.fromgregorian(date=today)
                jy, jm = j_today.year, j_today.month

            j_month_start = jdatetime.date(jy, jm, 1)
            if jm == 12:
                j_month_end = jdatetime.date(jy + 1, 1, 1) - timedelta(days=1)
            else:
                j_month_end = jdatetime.date(jy, jm + 1, 1) - timedelta(days=1)

            month_start = j_month_start.togregorian()
            month_end = j_month_end.togregorian()

            grid_start = start_of_week_saturday(month_start)
            grid_end = start_of_week_saturday(month_end) + timedelta(days=7)

            qs_month = qs.filter(
                models.Q(repeat_weekly=False, start_date__gte=grid_start, start_date__lt=grid_end)
                |
                models.Q(repeat_weekly=True, repeat_until__isnull=True, start_date__lt=grid_end)
                |
                models.Q(repeat_weekly=True, repeat_until__gte=grid_start)
            ).order_by("start_date", "starts_at")

            exceptions, overrides, move_by_original, moved_into_range = fetch_exceptions_overrides_moves(qs_month, grid_start, grid_end)

            grid_days = []
            d = grid_start
            while d < grid_end:
                grid_days.append(d)
                d += timedelta(days=1)

            events_by_date = {d: [] for d in grid_days}

            # map series for moved building
            series_by_id = {s.id: s for s in qs_month}

            # normal occurrences (skip moved originals)
            for series in qs_month:
                for occ in occurs_in_range(series, grid_start, grid_end):
                    key = (series.id, occ)

                    # ✅ if moved, skip original date
                    if key in move_by_original:
                        continue

                    if key in exceptions:
                        continue

                    ov = overrides.get(key)
                    occ_obj = build_occurrence(series, occ, ov)
                    events_by_date[occ].append(occ_obj)

            # ✅ add moved occurrences on their new_date
            for mv in moved_into_range:
                series = series_by_id.get(mv.series_id)
                if not series:
                    continue
                if mv.new_date in events_by_date:
                    events_by_date[mv.new_date].append(build_moved_occurrence(series, mv))

            weeks = []
            for w in range(0, len(grid_days), 7):
                row = []
                for d in grid_days[w:w+7]:
                    j = jdatetime.date.fromgregorian(date=d)
                    objs = []
                    for o in sorted(events_by_date[d], key=lambda o: (o.starts_at, o.ends_at)):
                        c = colors.get((o.course, o.olympiad)) or colors.get((o.course, None))
                        objs.append({
                            "obj": o,
                            "bg": c.bg_color if c else "var(--darkened-bg)",
                            "url": occurrence_url(o.series_id, o.occ_date, extra_params={"view": "month", "jy": jy, "jm": jm}),
                        })
                    row.append({
                        "date": d,
                        "is_current_month": (j.month == jm),
                        "is_today": (d == today),
                        "day_num": model_day_num_from_date(d),
                        "day_name": DAY_LABELS[model_day_num_from_date(d)],
                        "date_label_shamsi": shamsi_label_date(d),
                        "day_of_month": j.day,
                        "events": objs[:6],
                        "more_count": max(0, len(objs) - 6),
                    })
                weeks.append(row)

            if jm == 1:
                prev_jy, prev_jm = jy - 1, 12
            else:
                prev_jy, prev_jm = jy, jm - 1

            if jm == 12:
                next_jy, next_jm = jy + 1, 1
            else:
                next_jy, next_jm = jy, jm + 1

            j_today = jdatetime.date.fromgregorian(date=today)
            this_jy, this_jm = j_today.year, j_today.month
            month_start_day = jdatetime.date(jy, jm, 1).togregorian()

            ctx = dict(
                common,
                title="تقویم ماهانه",
                weeks=weeks,
                view_mode="month",
                month_title_shamsi=shamsi_title_date(month_start),

                prev_month_url=build_url({"view": "month", "jy": prev_jy, "jm": prev_jm}, keep_filters=True),
                this_month_url=build_url({"view": "month", "jy": this_jy, "jm": this_jm}, keep_filters=True),
                next_month_url=build_url({"view": "month", "jy": next_jy, "jm": next_jm}, keep_filters=True),
                clear_filters_url=build_url({"view": "month", "jy": jy, "jm": jm}, keep_filters=False),

                week_url=build_url({"view": "week", "week": month_start_day.strftime("%Y-%m-%d")}, keep_filters=True),
                day_url=build_url({"view": "day", "date": month_start_day.strftime("%Y-%m-%d")}, keep_filters=True),
                month_url=build_url({"view": "month", "jy": jy, "jm": jm}, keep_filters=True),

                jy=jy,
                jm=jm,
            )
            return TemplateResponse(request, "admin/course_notice_calendar_month.html", ctx)

        # ======================= WEEK / DAY VIEW =======================
        date_param = (request.GET.get("date") or "").strip()
        week_param = (request.GET.get("week") or "").strip()

        if view_mode == "day":
            if date_param:
                try:
                    ref_date = timezone.datetime.strptime(date_param, "%Y-%m-%d").date()
                except Exception:
                    ref_date = today
            else:
                ref_date = today
        else:
            if week_param:
                try:
                    ref_date = timezone.datetime.strptime(week_param, "%Y-%m-%d").date()
                except Exception:
                    ref_date = today
            else:
                ref_date = today

        week_start = start_of_week_saturday(ref_date)
        week_end = week_start + timedelta(days=7)
        week_end_display = week_start + timedelta(days=6)

        prev_week_date = week_start - timedelta(days=7)
        next_week_date = week_start + timedelta(days=7)

        qs_week = qs.filter(
            models.Q(repeat_weekly=False, start_date__gte=week_start, start_date__lt=week_end)
            |
            models.Q(repeat_weekly=True, repeat_until__isnull=True, start_date__lt=week_end)
            |
            models.Q(repeat_weekly=True, repeat_until__gte=week_start)
        ).order_by("start_date", "starts_at")

        exceptions, overrides, move_by_original, moved_into_range = fetch_exceptions_overrides_moves(qs_week, week_start, week_end)
        series_by_id = {s.id: s for s in qs_week}

        week_days = []
        for i in range(7):
            d = week_start + timedelta(days=i)
            day_num = model_day_num_from_date(d)
            week_days.append({
                "date": d,
                "day_num": day_num,
                "day_name": DAY_LABELS[day_num],
                "date_label_shamsi": shamsi_label_date(d),
            })

        events_by_date = {wd["date"]: [] for wd in week_days}

        # normal occurrences (skip moved originals)
        for series in qs_week:
            for occ in occurs_in_range(series, week_start, week_end):
                key = (series.id, occ)

                if key in move_by_original:
                    continue

                if key in exceptions:
                    continue

                ov = overrides.get(key)
                events_by_date[occ].append(build_occurrence(series, occ, ov))

        # add moved occurrences
        for mv in moved_into_range:
            series = series_by_id.get(mv.series_id)
            if not series:
                continue
            if mv.new_date in events_by_date:
                events_by_date[mv.new_date].append(build_moved_occurrence(series, mv))

        week = []
        for wd in week_days:
            d = wd["date"]
            day_objs = sorted(events_by_date[d], key=lambda o: (o.starts_at, o.ends_at))
            laid = layout_day_events(day_objs, day_start_min, day_end_min)

            events = []
            for ev in laid:
                s, e = ev["s"], ev["e"]
                top_pct = ((s - day_start_min) / total_minutes) * 100.0
                height_pct = ((e - s) / total_minutes) * 100.0

                cols = max(ev["cols"], 1)
                col = ev["col"]
                width_pct = 100.0 / cols
                left_pct = col * width_pct

                obj = ev["obj"]
                c = colors.get((obj.course, obj.olympiad)) or colors.get((obj.course, None))

                events.append({
                    "bg": c.bg_color if c else "var(--darkened-bg)",
                    "obj": obj,
                    "url": occurrence_url(
                        obj.series_id,
                        obj.occ_date,
                        extra_params={"view": view_mode, "week": week_start.strftime("%Y-%m-%d")}
                    ),
                    "top_pct": top_pct,
                    "height_pct": height_pct,
                    "left_pct": left_pct,
                    "width_pct": width_pct,
                    "label_time": f"{obj.starts_at.strftime('%H:%M')} - {obj.ends_at.strftime('%H:%M')}",
                })

            week.append({
                "date": d,
                "day_num": wd["day_num"],
                "day_name": wd["day_name"],
                "date_label_shamsi": wd["date_label_shamsi"],
                "events": events,
            })

        hours = list(range(start_hour, end_hour + 1))

        selected_date = ref_date
        selected_day_num = model_day_num_from_date(selected_date)

        if view_mode == "day":
            week = [w for w in week if w["date"] == selected_date]

            prev_date = selected_date - timedelta(days=1)
            next_date = selected_date + timedelta(days=1)

            prev_day_url = build_url({"view": "day", "date": prev_date.strftime("%Y-%m-%d")}, keep_filters=True)
            today_url = build_url({"view": "day", "date": today.strftime("%Y-%m-%d")}, keep_filters=True)
            next_day_url = build_url({"view": "day", "date": next_date.strftime("%Y-%m-%d")}, keep_filters=True)
            clear_filters_url = build_url({"view": "day", "date": selected_date.strftime("%Y-%m-%d")}, keep_filters=False)

            day_url = build_url({"view": "day", "date": selected_date.strftime("%Y-%m-%d")}, keep_filters=True)
        else:
            prev_day_url = None
            today_url = None
            next_day_url = None
            clear_filters_url = build_url({"view": "week", "week": week_start.strftime("%Y-%m-%d")}, keep_filters=False)
            day_url = build_url({"view": "day", "date": today.strftime("%Y-%m-%d")}, keep_filters=True)

        now = timezone.localtime()
        now_min = now.hour * 60 + now.minute
        in_time_range = day_start_min <= now_min <= day_end_min

        is_today_in_day_view = (view_mode == "day" and selected_date == today)
        show_now_line = in_time_range and (view_mode == "week" or is_today_in_day_view)
        now_top_pct = ((now_min - day_start_min) / total_minutes) * 100.0 if show_now_line else None

        week_start_j = jdatetime.GregorianToJalali(week_start.year, week_start.month, week_start.day)
        jy = week_start_j.jyear
        jm = week_start_j.jmonth

        ctx = dict(
            common,
            title="تقویم هفتگی" if view_mode == "week" else "تقویم روزانه",
            week=week,
            hours=hours,

            today_gdate=today_gdate,
            days=[(i, DAY_LABELS[i]) for i in range(1, 8)],

            day_url=build_url({"view": "day", "date": week_start.strftime("%Y-%m-%d")}, keep_filters=True),
            week_url=build_url({"view": "week", "week": week_start.strftime("%Y-%m-%d")}, keep_filters=True),
            month_url=build_url({"view": "month", "jy": jy, "jm": jm}, keep_filters=True),

            prev_day_url=prev_day_url,
            today_url=today_url,
            next_day_url=next_day_url,
            clear_filters_url=clear_filters_url,

            selected_date_iso=selected_date.strftime("%Y-%m-%d"),
            selected_day_num=selected_day_num,

            week_start_iso=week_start.strftime("%Y-%m-%d"),

            show_now_line=show_now_line,
            now_top_pct=now_top_pct,
            now_time_label=now.strftime("%H:%M"),

            prev_week_url=build_url({"view": "week", "week": prev_week_date.strftime("%Y-%m-%d")}, keep_filters=True),
            next_week_url=build_url({"view": "week", "week": next_week_date.strftime("%Y-%m-%d")}, keep_filters=True),
            this_week_url=build_url({"view": "week"}, keep_filters=True),
            week_range_label=(f"{shamsi_label_date(week_start)} تا {shamsi_label_date(week_end_display)}"),
        )

        return TemplateResponse(request, "admin/course_notice_calendar.html", ctx)

@admin.register(CourseNoticeException)
class CourseNoticeExceptionAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    list_display = ("id", "series", "date", "created_at")
    list_filter = ("series__course", "series__olympiad")
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    search_fields = ("series__topic", "series__teacher")

@admin.register(CourseNoticeOverride)
class CourseNoticeOverrideAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    list_display = ("id", "series", "date")
    list_filter = ("series__course", "series__olympiad")
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    search_fields = ("series__topic", "series__teacher")

@admin.register(CourseNoticeMove)
class CourseNoticeMoveAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "series",
        "original_date",
        "new_date",
        "starts_at",
        "ends_at",
        "teacher",
        "number_of_period",
        "created_at",
    )
    list_filter = (
        "series__course",
        "series__olympiad",
        "created_at",
    )
    search_fields = (
        "series__id",
        "series__course__name",
        "series__olympiad__name",
        "teacher__name",
        "topic",
    )
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    autocomplete_fields = ("series",)
    date_hierarchy = "new_date"
    ordering = ("-created_at",)

    fieldsets = (
        ("سری و تاریخ‌ها", {
            "fields": ("series", "original_date", "new_date")
        }),
        ("اطلاعات جلسه (Snapshot)", {
            "fields": ("topic", "starts_at", "ends_at", "teacher", "number_of_period", "course_link")
        }),
        ("سیستم", {
            "fields": ("created_by", 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
        }),
    )

class ColorPickerWidget(forms.TextInput):
    input_type = "color"

class CourseNoticeColorForm(forms.ModelForm):
    class Meta:
        model = CourseNoticeColor
        fields = "__all__"
        widgets = {
            "bg_color": ColorPickerWidget()}

@admin.register(CourseNoticeColor)
class courseNoticeColorAdmin(admin.ModelAdmin):
    form = CourseNoticeColorForm
    list_display = ("id", "course", "olympiad", "bg_swatch")
    list_filter = ("course", "olympiad")
    search_fields = ("course__name", "olympiad__name")

    def _swatch(self, color):
        return format_html(
            '<span style="display:inline-block;width:22px;height:22px;'
            'border:1px solid #999;border-radius:6px;vertical-align:middle;'
            'background:{};"></span> <code>{}</code>',
            color, color
        )

    @admin.display(description="پس‌زمینه")
    def bg_swatch(self, obj):
        return self._swatch(obj.bg_color)
