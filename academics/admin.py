from django.contrib import admin
from .models import Olympiad, Course, Session, ImportantFile
from base_models.admin import UserTrackedAdminMixin
from django import forms
import jdatetime
from dal import autocomplete

# Register your models here.
@admin.register(Olympiad)
class olympiadAdmin(admin.ModelAdmin):
    list_display = ("name",)
    list_display_links = ("name",)

@admin.register(Course)
class olympiadAdmin(admin.ModelAdmin):
    list_display = ("name",)
    list_display_links = ("name",)

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

class SessionAdminForm(forms.ModelForm):
    date_jalali = forms.CharField(
        required=True,
        label="تاریخ جلسه (شمسی)",
        help_text="مثال: 1404/07/01"
    )

    number_of_session = forms.CharField(label="ترتیب جلسه")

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
            j = jdatetime.date.fromgregorian(date=self.instance.date)
            self.fields["date_jalali"].initial = j.strftime("%Y/%m/%d")

    def _parse_jalali(self, val: str):
        val = (val or "").strip().translate(PERSIAN_DIGITS)
        y, m, d = map(int, val.split("/"))
        return jdatetime.date(y, m, d).togregorian()

    def clean_date_jalali(self):
        try:
            return self._parse_jalali(self.cleaned_data.get("date_jalali"))
        except Exception:
            raise forms.ValidationError("فرمت تاریخ جلسه شمسی صحیح نیست (مثال: 1404/07/01)")

    def clean_number_of_session(self):
        value = self.cleaned_data.get("number_of_session", "")
        value = str(value).translate(PERSIAN_DIGITS)

        try:
            return int(value)
        except ValueError:
            raise forms.ValidationError("شماره جلسه باید عدد باشد.")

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
class SessionAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    form = SessionAdminForm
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
    number_of_file = forms.CharField(label="شماره فایل")

    def clean_number_of_file(self):
        value = self.cleaned_data.get("number_of_file", "")
        value = str(value).translate(PERSIAN_DIGITS)

        try:
            return int(value)
        except ValueError:
            raise forms.ValidationError("شماره فایل باید عدد باشد.")

@admin.register(ImportantFile)
class ImportantFileAdmin(UserTrackedAdminMixin, admin.ModelAdmin):
    form = ImportantFileAdminForm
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
