from django.contrib import admin, messages
from .models import Profile, Teacher
from .record_identity import clean_identifier, resolve_membership
from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from .profile_import import ImportProblem, can_import, import_profiles
from django.template.response import TemplateResponse
from django.shortcuts import redirect
from django.urls import path
from .forms import ExcelUploadForm

User = get_user_model()

class StaffUserFilter(admin.SimpleListFilter):
    title = "کاربر (فقط ادمین‌ها)"
    parameter_name = "history_user"

    def lookups(self, request, model_admin):
        staff = User.objects.filter(is_staff=True)
        return [(u.id, u.get_full_name() or u.username) for u in staff]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(history_user_id=self.value())
        return queryset

# Register your models here.
class LinkedRecordForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.identifier_field in self.fields:
            self.fields[self.identifier_field].disabled = True

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        identifier = data[self.identifier_field]
        if not self.instance.pk:
            try:
                identifier = clean_identifier(identifier, self.identifier_length)
            except ValidationError as exc:
                self.add_error(self.identifier_field, exc)
                return data
        scope = {field: data[field] for field in self.membership_fields}
        self.instance.user = resolve_membership(self._meta.model, self.instance, self.identifier_field,
                                                identifier, scope)
        if not self.instance.pk:
            data[self.identifier_field] = self.instance.user.username
        return data


class profileAdminForm(LinkedRecordForm):
    identifier_field = "national_code"
    identifier_length = 10
    membership_fields = ("course", "olympiad")

    class Meta:
        model = Profile
        exclude = ("user",)


@admin.register(Profile)
class profileAdmin(admin.ModelAdmin):
    form = profileAdminForm
    list_display = ("first_name", "last_name", "course", "olympiad", "year", "gender", "national_code", "mobile_number", "parent_mobile_number", "grade", "education", "province", "city", "school_type", "school", "gmail")
    list_filter = ("course", "olympiad", "gender", "grade")
    search_fields = ("user__username", "first_name", "last_name", "mobile_number", "parent_mobile_number")

    change_list_template = "admin/profile_changelist.html"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path("upload-excel/", self.admin_site.admin_view(self.upload_excel), name="profile_upload_excel")
        ]
        return custom_urls + urls
    
    def upload_excel(self, request):
        if not can_import(request.user):
            raise PermissionDenied
        form = ExcelUploadForm(request.POST, request.FILES) if request.method == "POST" else ExcelUploadForm()
        problems = []
        if request.method == "POST" and form.is_valid():
            try:
                totals = import_profiles(form.cleaned_data["file"], request.user)
            except ImportProblem as exc:
                form.add_error("file", exc.detail)
                problems = exc.errors
            else:
                messages.success(request, "ایجاد: {created}، ویرایش: {updated}، بدون تغییر: {unchanged}".format(**totals))
                return redirect(request.path)

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "آپلود فایل اکسل",
            "form": form,
            "problems": problems,
        }
        return TemplateResponse(request, 'admin/upload_excel.html', context)

class teacherAdminForm(LinkedRecordForm):
    identifier_field = "mobile_number"
    identifier_length = 11
    membership_fields = ("olympiad",)
    mobile_number = forms.CharField(label="شماره موبایل", required=True)

    class Meta:
        model = Teacher
        exclude = ("user",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["mobile_number"] = self.instance.user.username


@admin.register(Teacher)
class teacherAdmin(admin.ModelAdmin):
    form = teacherAdminForm
    list_display = ("name", "olympiad", )
    list_filter = ("olympiad", )
    search_fields = ("user__username", "name")
