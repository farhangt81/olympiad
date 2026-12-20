from django.db import models
from django.contrib.auth.models import User
from academics.models import Olympiad, Course

# Create your models here.
class Profile(models.Model):
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name='profile', verbose_name='کاربر')

    course = models.ForeignKey(Course, on_delete=models.PROTECT, verbose_name="کلاس")
    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المپیاد")

    year = models.SmallIntegerField(verbose_name="سال", null=True, blank=True)
    first_name = models.CharField(verbose_name="نام", null=True, blank=True)
    last_name = models.CharField(verbose_name="نام خانوادگی", null=True, blank=True)
    gender = models.CharField(max_length=5, verbose_name="جنسیت", null=True, blank=True)
    # Keep extra space for identifiers and phone numbers already stored in SQLite.
    national_code = models.CharField(max_length=11, verbose_name='کد ملی')
    mobile_number = models.CharField(max_length=12, verbose_name="شماره موبایل", null=True, blank=True)
    parent_mobile_number = models.CharField(max_length=12, verbose_name="شماره موبایل اولیا", null=True, blank=True)
    grade = models.CharField(verbose_name="پایه", null=True, blank=True)
    education = models.CharField(verbose_name="رشته تحصیلی" , null=True, blank=True)
    province = models.CharField(verbose_name="استان", null=True, blank=True)
    city = models.CharField(verbose_name="شهر", null=True, blank=True)
    school_type = models.CharField(verbose_name="نوع مدرسه", null=True, blank=True)
    school = models.CharField(verbose_name="نام مدرسه", null=True, blank=True)
    gmail = models.EmailField(verbose_name='جیمیل', null=True, blank=True)

    class Meta:
        verbose_name = "پروفایل دانش پژوه"
        verbose_name_plural = "پروفایل‌ دانش پژوه‌ها"

class Teacher(models.Model):
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name='teacher', verbose_name='کاربر')
    name = models.CharField(verbose_name="نام و نام خانوادگی")

    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المپیاد")

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "استاد"
        verbose_name_plural = "اساتید"
