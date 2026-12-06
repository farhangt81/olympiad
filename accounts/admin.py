from django.contrib import admin, messages
from .models import Profile, Teacher
from django import forms
from django.contrib.auth import get_user_model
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
class profileAdminForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # 🔑 make user NOT required in admin
        if "user" in self.fields:
            self.fields["user"].required = False

    def clean_national_code(self):
        code = (self.cleaned_data.get("national_code") or "").strip()
        if not code:
            raise forms.ValidationError("کد ملی الزامی است.")
        if (not code.isdigit()) or len(code) != 10:
            raise forms.ValidationError("کد ملی باید ۱۰ رقم و فقط عدد باشد.")
        return code
    
    def save(self, commit=True):
        profile = super().save(commit=False)

        code = (profile.national_code or "").strip()
            
        user = User.objects.filter(username=code).first()

        if not user:
            user = User(username=code, is_active=True)
            user.set_password(code)
            user.save()
    
        profile.user = user

        if commit:
            profile.save()
            self.save_m2m()
        return profile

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

    # ✅ hide user field on CREATE only
    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        if obj is None and "user" in fields:
            fields.remove("user")
        return fields

class teacherAdminForm(forms.ModelForm):
    mobile_number = forms.CharField(label="شماره موبایل", max_length=11, required=True)

    class Meta:
        model = Teacher
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # 🔑 make user NOT required in admin
        if "user" in self.fields:
            self.fields["user"].required = False

        # if editing and user exists, prefill mobile from username (optional)
        if self.instance.pk and getattr(self.instance, "user_id", None):
            if self.instance.user and self.instance.user.username:
                self.fields["mobile_number"].initial = self.instance.user.username

    def clean_mobile_number(self):
        m = (self.cleaned_data.get("mobile_number") or "").strip()
        # simple Iran format: 11 digits and numeric
        if (not m.isdigit()) or len(m) != 11:
            raise forms.ValidationError("شماره موبایل باید ۱۱ رقم و فقط عدد باشد.")
        return m
    
    def save(self, commit=True):
        teacher = super().save(commit=False)
        mobile = self.cleaned_data["mobile_number"]
            
        if not getattr(teacher, "user_id", None):
            user = User.objects.filter(username=mobile).first()
            if not user:
                user = User(
                    username=mobile,
                    first_name=getattr(teacher, "first_name", "") or "",
                    last_name=getattr(teacher, "last_name", "") or "",
                    is_active=True,
                )
                user.set_password(mobile)  # password = mobile (hashed)
                user.save()
            teacher.user = user
        else:
            # OPTIONAL: if you want to update username/password when mobile changes
            user = teacher.user
            if user.username != mobile:
                user.username = mobile
                user.set_password(mobile)
                user.save()

        if commit:
            teacher.save()
            self.save_m2m()
        return teacher

@admin.register(Teacher)
class teacherAdmin(admin.ModelAdmin):
    form = teacherAdminForm
    list_display = ("name", "olympiad", )
    list_filter = ("olympiad", )
    search_fields = ("user__username", "name")

    # def get_search_results(self, request, queryset, search_term):

    #     queryset, use_distinct = super().get_search_results(
    #         request, queryset, search_term
    #     )

    #     olympiad_id = request.GET.get("olympiad")

    #     if olympiad_id:
    #         queryset = queryset.filter(olympiad_id=olympiad_id)

    #     return queryset, use_distinct

    # ✅ hide user field on CREATE only
    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        if obj is None and "user" in fields:
            fields.remove("user")
        return fields
