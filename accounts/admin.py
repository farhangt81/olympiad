from django.contrib import admin, messages
from .models import Profile, Teacher
from .record_identity import clean_identifier, resolve_membership
from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
import pandas as pd
from django.template.response import TemplateResponse
from django.shortcuts import redirect
from django.urls import path
from .forms import ExcelUploadForm
from academics.models import Course, Olympiad
from django.db import transaction, utils
import io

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
        if self.instance.pk:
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
        if not (self.has_add_permission(request) and request.user.has_perm("auth.add_user")):
            raise PermissionDenied
        if request.method == "POST":
            form = ExcelUploadForm(request.POST or None, request.FILES or None)

            if form.is_valid():
                
                file = request.FILES["file"]
                try:
                    with transaction.atomic():
                        # --- Reading Excel and Initial Validation ---
                        # Use io.BytesIO to handle the uploaded file in memory
                        file_io = io.BytesIO(file.read())
                        df = pd.read_excel(file_io)

                        # Define expected columns
                        expected_columns = [
                            'نام', 'نام خانوادگی', 'کد ملی', 'المپیاد', 'دوره', 'پایه', 'رشته تحصیلی', 'جنسیت',
                            'شماره موبایل', 'موبایل اولیا', 'شهر و استان', 'نام مدرسه', 'نوع مدرسه', 'سال', 'جیمیل',
                        ]

                        # Check for missing columns
                        missing_columns = [col for col in expected_columns if col not in df.columns]
                        if missing_columns:
                            # Use messages to display error to user
                            messages.error(request, f"ستون‌های مورد انتظار در فایل اکسل یافت نشدند: {', '.join(missing_columns)}")
                            raise ValueError("Invalid Excel format: missing columns") # Stay on the same page
                        

                        def excel_value(value, default=None):
                            if pd.isna(value):
                                return default
                            return value
                        
                        profiles_before= Profile.objects.count()

                        for index, row in df.iterrows():
                            try:
                                national_code = excel_value(row["کد ملی"])
                                if not national_code:
                                    messages.error(request, f"خطا در ردیف {index + 2}: کد ملی الزامی هست.")
                                    raise ValueError("Invalid Excel Format: missing national code")
                                
                                national_code = str(national_code)
                                length = len(national_code)
                                if length < 10:
                                    national_code = "0" * (10 - length) + national_code

                                user, created = User.objects.get_or_create(username=national_code)
                                if created:
                                    user.set_password(national_code)
                                    user.save()
                            
                                olympiad_name = row["المپیاد"].replace("طلاگیری ", "").replace("المپیاد ", "")
                                olympiad = Olympiad.objects.filter(name=olympiad_name).first()

                                year = row["سال"]

                                course_name = row["دوره"].split(" المپیاد")[0]
                                course = Course.objects.filter(name=course_name, semester=year).first()
                                
                                if course is None:
                                    messages.error(request, f"خطا در ردیف {index + 2}: نام دوره در کلاس های ثبت شده یافت نشد.")
                                    raise ValueError("Invalid Excel: Not found course name")

                                city_province_raw = excel_value(row.get("شهر و استان"), "")

                                parts = city_province_raw.split("،")

                                province = parts[0].replace("استان ", "") if len(parts) > 0 else ""
                                city = parts[1] if len(parts) > 1 else ""

                                gender = "پسر" if excel_value(row.get("جنسیت")) == 1 else "دختر"

                                data = dict(
                                    user=user,
                                    olympiad=olympiad,
                                    course=course,
                                    year=year,
                                    first_name=excel_value(row.get("نام")),
                                    last_name=excel_value(row.get("نام خانوادگی")),
                                    gender=gender,
                                    national_code=national_code,
                                    mobile_number=excel_value(row.get("شماره موبایل")),
                                    parent_mobile_number=excel_value(row.get("موبایل اولیا")),
                                    grade=excel_value(row.get("پایه")),
                                    education=excel_value(row.get("رشته تحصیلی")),
                                    province=province,
                                    city=city,
                                    school_type=excel_value(row.get("نوع مدرسه")),
                                    school=excel_value(row.get("نام مدرسه")),
                                    gmail=excel_value(row.get("جیمیل"))
                                )

                                profile, created = Profile.objects.get_or_create(**data)
                            
                                if created:
                                    print(f'✅ پروفایل {profile.first_name} ایجاد شد')
                                else:
                                    print(f'⚠️  پروفایل {profile.first_name} از قبل موجود بود')
                                
                            except KeyError as e:
                                messages.error(request, f"خطا در پردازش ردیف {index + 2}: کلید ستون نامعتبر {e}. لطفا ستون‌ها را بررسی کنید.")
                                raise
                            
                            except Exception as e:
                                messages.error(request, f"خطای غیرمنتظره در پردازش ردیف {index + 2} (کد ملی: {row.get('کد ملی')}): {e}")
                                raise
                        
                        profiles_after = Profile.objects.count()

                        messages.success(request,
                            f'\n🎉 عملیات موفق!\n'
                            f'تعداد پروفایل‌های جدید: {profiles_after - profiles_before}\n'
                        )
                        return redirect(request.path)
                    
                except utils.OperationalError as e:
                    messages.error(request, f"خطای پایگاه داده: پایگاه داده قفل شده است. لطفاً چند لحظه دیگر امتحان کنید یا دیگر درخواست‌ها را ببندید. ({e})")
                    return redirect(request.path)
                    
                except KeyError as e:
                    messages.error(request, f"خطای کلید: ستون مورد نظر یافت نشد. جزئیات: {e}. لطفاً فایل اکسل را بررسی کنید.")
                    return redirect(request.path)
                    
                except Exception as e:
                    return redirect(request.path)

            else:
                # If form is not valid (e.g., file not uploaded)
                messages.error(request, "لطفاً یک فایل اکسل معتبر برای آپلود انتخاب کنید.")
                # The form will re-render with its errors already attached
            
        else:
            # For GET requests, show a blank form
            form = ExcelUploadForm()

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "آپلود فایل اکسل",
            "form": form,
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
