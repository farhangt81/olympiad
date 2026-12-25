from dal import autocomplete
from django import forms
from django.contrib import admin
from django.contrib.admin.options import IncorrectLookupParameters
from django.contrib.admin.views.main import ERROR_FLAG
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest
from django.urls import path
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET

from base_models.admin import UserTrackedAdminMixin
from olympiad.admin_excel import excel_response
from .materials import missing_local_file
from .models import Olympiad, Course, Session, ImportantFile
from .validation import format_jalali_date, parse_jalali_date


class MaterialExcelMixin:
    change_list_template = "admin/academics/material_change_list.html"

    def get_urls(self):
        opts = self.model._meta
        return [
            path("export.xlsx", self.admin_site.admin_view(self.export_excel),
                 name=f"{opts.app_label}_{opts.model_name}_export_excel"),
        ] + super().get_urls()

    @method_decorator(require_GET)
    def export_excel(self, request):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        try:
            # A failed admin lookup normally redirects to an unfiltered ?e=1.
            if ERROR_FLAG in request.GET or "\x00" in request.GET.get("q", ""):
                raise IncorrectLookupParameters
            listing = self.get_changelist_instance(request)
            for spec in listing.filter_specs:
                if (isinstance(spec, admin.SimpleListFilter) and spec.value() is not None
                        and spec.value() not in dict(spec.lookup_choices)):
                    raise IncorrectLookupParameters
        except IncorrectLookupParameters:
            return HttpResponseBadRequest("فیلترهای فهرست معتبر نیستند.")

        # queryset preserves search, ordering and model visibility across all pages.
        rows = (self.excel_row(request, obj) for obj in listing.queryset.iterator())
        return excel_response(self.excel_filename, self.model._meta.verbose_name_plural, self.excel_headers, rows)

    @staticmethod
    def file_link(request, field):
        if field and not missing_local_file(field):
            return request.build_absolute_uri(field.url)
        return None

# Register your models here.
@admin.register(Olympiad)
class olympiadAdmin(admin.ModelAdmin):
    list_display = ("name",)
    list_display_links = ("name",)

@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    fields = ("name", "semester")
    list_display = ("name",)
    list_display_links = ("name",)


class SessionAdminForm(forms.ModelForm):
    date_jalali = forms.CharField(
        required=True,
        label="تاریخ جلسه (شمسی)",
        help_text="مثال: 1404/07/01"
    )

    number_of_session = forms.IntegerField(label="ترتیب جلسه", widget=forms.TextInput(attrs={"inputmode": "numeric"}))

    class Meta:
        model = Session
        fields = "__all__"

        widgets = {
            "teacher": autocomplete.ModelSelect2(
                url="teacher-autocomplete",
                forward=["olympiad"],
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if "date" in self.fields:
            self.fields["date"].required = False
            self.fields["date"].widget = forms.HiddenInput()

        # initial on edit
        if self.instance.pk and self.instance.date:
            self.fields["date_jalali"].initial = format_jalali_date(self.instance.date)

    def clean_date_jalali(self):
        try:
            return parse_jalali_date(self.cleaned_data["date_jalali"])
        except (ValueError, OverflowError) as exc:
            raise forms.ValidationError("فرمت تاریخ جلسه شمسی صحیح نیست (مثال: 1404/07/01)") from exc

    def clean(self):
        cleaned = super().clean()

        # ✅ این‌ها الان gregorian هستند چون clean_* اجرا شده
        cleaned["date"] = cleaned.get("date_jalali")

        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)

        obj.date = self.cleaned_data.get("date")

        if commit:
            obj.save()
            self.save_m2m()
        return obj

class LectureNoteFilter(admin.SimpleListFilter):
    title = "فایل جزوه"
    parameter_name = "lecture_note"

    def lookups(self, request, model_admin):
        return (
            ("has_file", "آپلود شده"),
            ("no_file", "آپلود نشده"),
        )
    
    def queryset(self, request, queryset):
        if self.value() == "has_file":
            return queryset.exclude(lecture_note__isnull=True).exclude(lecture_note="")
        if self.value() == "no_file":
            return queryset.filter(lecture_note__isnull=True) | queryset.filter(lecture_note="")

class PracticeFileFilter(admin.SimpleListFilter):
    title = "فایل تکلیف"
    parameter_name = "practice"

    def lookups(self, request, model_admin):
        return (
            ("has_file", "آپلود شده"),
            ("no_file", "آپلود نشده"),
        )

    def queryset(self, request, queryset):
        if self.value() == "has_file":
            return queryset.exclude(practice__isnull=True).exclude(practice="")
        if self.value() == "no_file":
            return queryset.filter(practice__isnull=True) | queryset.filter(practice="")

@admin.register(Session)
class SessionAdmin(MaterialExcelMixin, UserTrackedAdminMixin, admin.ModelAdmin):
    form = SessionAdminForm
    list_select_related = ("course", "olympiad", "teacher")
    excel_filename = "sessions.xlsx"
    excel_headers = (
        "ترتیب جلسه", "عنوان جلسه", "کلاس", "دوره", "المپیاد", "استاد", "تاریخ جلسه (شمسی)",
        "تاریخ جلسه (میلادی)", "وضعیت ویدیو", "مبحث جلسه", "موضوع جلسه", "لینک جزوه",
        "جزوه وجود ندارد", "لینک تمرین", "تمرین وجود ندارد", "زمان ایجاد (شمسی)",
    )

    def excel_row(self, request, obj):
        return (
            obj.number_of_session, obj.title, obj.course.name, obj.course.semester,
            obj.olympiad.name if obj.olympiad else None, obj.teacher.name, format_jalali_date(obj.date),
            obj.date, obj.get_video_status_display(), obj.section, obj.topic, self.file_link(request, obj.lecture_note),
            obj.lecture_note_not_exist, self.file_link(request, obj.practice), obj.practice_not_exist,
            obj.shamsi_created_at(),
        )

    list_display = ("number_of_session","title" ,"course", "olympiad", "teacher", "video_status", "section", "topic", "shamsi_date", "shamsi_created_at")
    sortable_by = ("number_of_session", "video_status", "shamsi_created_at", "shamsi_date")
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    list_filter = ("course", "olympiad", "video_status", LectureNoteFilter, PracticeFileFilter)

    search_fields = (
        "topic",
        "teacher__name",
        "course__name",
        "olympiad__name",
    )

    fieldsets = (
        ("اطلاعات فایل", {
            "fields": ("course", "olympiad", "title", "number_of_session", "teacher", "section", "topic", "video_status", "date_jalali", "lecture_note", "lecture_note_not_exist", "practice", "practice_not_exist")
        }),
        ("سیستم", {
            "fields": ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
        }),
    )

    @admin.display(ordering="created_at", description="زمان ایجاد")
    def shamsi_created_at(self, obj):
        return obj.shamsi_created_at()

    @admin.display(ordering="date", description="زمان برگزاری")
    def shamsi_date(self, obj):
        return obj.shamsi_date()

class ImportantFileAdminForm(forms.ModelForm):
    number_of_file = forms.IntegerField(label="شماره فایل", widget=forms.TextInput(attrs={"inputmode": "numeric"}))

@admin.register(ImportantFile)
class ImportantFileAdmin(MaterialExcelMixin, UserTrackedAdminMixin, admin.ModelAdmin):
    form = ImportantFileAdminForm
    list_select_related = ("course", "olympiad")
    excel_filename = "important-files.xlsx"
    excel_headers = ("شماره فایل", "عنوان فایل", "کلاس", "دوره", "المپیاد", "لینک فایل", "زمان ایجاد (شمسی)")

    def excel_row(self, request, obj):
        return (
            obj.number_of_file, obj.title, obj.course.name, obj.course.semester,
            obj.olympiad.name if obj.olympiad else None, self.file_link(request, obj.file), obj.shamsi_created_at(),
        )

    list_display = ("number_of_file", "title", "course", "olympiad", "shamsi_created_at")
    sortable_by = ("number_of_file", "shamsi_created_at")
    readonly_fields = ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
    list_filter = ("course", "olympiad")

    search_fields = (
        "title",
        "course__name",
        "olympiad__name",
    )

    fieldsets = (
        ("اطلاعات فایل", {
            "fields": ("course", "olympiad", "number_of_file", "title", "file")
        }),
        ("سیستم", {
            "fields": ('created_by', 'updated_by', 'shamsi_created_at', 'shamsi_updated_at')
        }),
    )

    @admin.display(ordering="created_at", description="زمان ایجاد")
    def shamsi_created_at(self, obj):
        return obj.shamsi_created_at()
