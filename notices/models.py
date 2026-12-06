from django.db import models
from django.utils import timezone
import jdatetime
from academics.models import Olympiad, Course
from base_models.models import UserTrackedModel
from accounts.models import Profile, Teacher

PERSIAN_MONTHS = {
    1: "فروردین", 2: "اردیبهشت", 3: "خرداد", 4: "تیر",
    5: "مرداد", 6: "شهریور", 7: "مهر", 8: "آبان",
    9: "آذر", 10: "دی", 11: "بهمن", 12: "اسفند",
}

# Create your models here.
class Notice(UserTrackedModel):
    id = models.BigAutoField(primary_key=True)
    text = models.TextField(verbose_name="متن")
    link = models.URLField(verbose_name="لینک", blank=True, null=True)
    show_to_all = models.BooleanField("نمایش به همه")

    course = models.ForeignKey(Course, on_delete=models.PROTECT, null=True, blank=True, verbose_name="کلاس")
    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المپیاد")

    user_national_code = models.CharField(max_length=10, verbose_name="کد ملی دانش پژوه", blank=True, null=True)

    class Meta:
        verbose_name = "اطلاعیه"
        verbose_name_plural = "اطلاعیه‌ها"
        ordering = ['-created_at']

    def shamsi_created_at(self):
        if self.created_at:
            dt_local = timezone.localtime(self.created_at)
            jdate = jdatetime.datetime.fromgregorian(date=dt_local)
            return jdate.strftime("%H:%M:%S %Y/%m/%d")
        return "-"
    shamsi_created_at.short_description = "زمان ایجاد"

    def save(self, *args, **kwargs):
        if self.user_national_code:
            l = len(self.user_national_code)
            if l < 10:
                self.user_national_code = "0" * (10 - l) + self.user_national_code
        super().save(*args, **kwargs)

class TeacherNotice(UserTrackedModel):
    id = models.BigAutoField(primary_key=True)
    text = models.TextField(verbose_name="متن")
    link = models.URLField(verbose_name="لینک", blank=True, null=True)
    show_to_all = models.BooleanField(verbose_name="نمایش به همه")

    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المپیاد")

    user_mobile_number = models.CharField(max_length=11, verbose_name="موبایل استاد", blank=True, null=True)

    class Meta:
        verbose_name = "اطلاعیه اساتید"
        verbose_name_plural = "اطلاعیه‌های اساتید"
        ordering = ['-created_at']

    def shamsi_created_at(self):
        if self.created_at:
            dt_local = timezone.localtime(self.created_at)
            jdate = jdatetime.datetime.fromgregorian(date=dt_local)
            return jdate.strftime("%H:%M:%S %Y/%m/%d")
        return "-"
    shamsi_created_at.short_description = "زمان ایجاد"

class CourseNotice(UserTrackedModel):
    id = models.BigAutoField(primary_key=True)

    course = models.ForeignKey(Course, on_delete=models.PROTECT, null=True, blank=True, verbose_name="کلاس")
    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المپیاد")

    topic = models.CharField(default="", max_length=200, verbose_name="مبحث")
    # ✅ تاریخِ اولین جلسه (Gregorian در DB)
    start_date = models.DateField(verbose_name="تاریخ شروع")
    # ✅ Recurrence (فعلاً فقط weekly)
    repeat_weekly = models.BooleanField(default=False, verbose_name="تکرار هفتگی")
    repeat_until = models.DateField(null=True, blank=True, verbose_name="تکرار تا تاریخ")  # پیشنهاد اصلی

    starts_at = models.TimeField(verbose_name="زمان شروع")
    ends_at = models.TimeField(verbose_name="زمان پایان")
    teacher = models.ForeignKey(Teacher, verbose_name="استاد", on_delete=models.PROTECT)
    number_of_period = models.PositiveSmallIntegerField(default=1, verbose_name="تعداد زنگ")

    course_link = models.URLField(null=True, blank=True, verbose_name="لینک کلاس")

    class Meta:
        verbose_name = "اطلاعیه ‌کلاس‌ها"
        verbose_name_plural = "اطلاعیه‌های کلاس‌ها"
        ordering = ['-id']

    def __str__(self):
        return f"کلاس {self.course} {self.olympiad}"

    def shamsi_start_date(self):
        if not self.start_date:
            return "-"
        j = jdatetime.date.fromgregorian(date=self.start_date)
        month_fa = PERSIAN_MONTHS[j.month]
        return f"{j.day} {month_fa} {j.year}"
    shamsi_start_date.short_description = "تاریخ شروع"

    def shamsi_repeat_until(self):
        if not self.repeat_until:
            return "-"
        j = jdatetime.date.fromgregorian(date=self.repeat_until)
        month_fa = PERSIAN_MONTHS[j.month]
        return f"{j.day} {month_fa} {j.year}"
    shamsi_repeat_until.short_description = "تکرار تا تاریخ"

class CourseNoticeException(UserTrackedModel):
    series = models.ForeignKey(
        CourseNotice,
        on_delete=models.CASCADE,
        related_name="exceptions",
        verbose_name="سری اطلاعیه"
    )
    date = models.DateField(db_index=True, verbose_name="تاریخ حذف این جلسه")

    class Meta:
        unique_together = ("series", "date")
        verbose_name = "حذف یک جلسه از اطلاعیه"
        verbose_name_plural = "حذف جلسه‌ها از اطلاعیه"

class CourseNoticeOverride(UserTrackedModel):
    series = models.ForeignKey(
        CourseNotice,
        on_delete=models.CASCADE,
        related_name="overrides",
        verbose_name="سری اطلاعیه"
    )
    date = models.DateField(db_index=True, verbose_name="تاریخ این جلسه")

    # nullable means: if empty, inherit from series
    topic = models.CharField(max_length=200, blank=True, default="", verbose_name="مبحث")
    starts_at = models.TimeField(null=True, blank=True, verbose_name="زمان شروع")
    ends_at = models.TimeField(null=True, blank=True, verbose_name="زمان پایان")
    teacher = models.ForeignKey(Teacher, verbose_name="استاد", on_delete=models.PROTECT, blank=True, null=True)
    number_of_period = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="تعداد زنگ")

    course_link = models.URLField(null=True, blank=True, verbose_name="لینک کلاس")

    class Meta:
        unique_together = ("series", "date")
        verbose_name = "ویرایش یک جلسه از اطلاعیه"
        verbose_name_plural = "ویرایش جلسه‌ها از اطلاعیه"

class CourseNoticeMove(UserTrackedModel):
    series = models.ForeignKey("CourseNotice", on_delete=models.CASCADE, related_name="moves")
    original_date = models.DateField(db_index=True)
    new_date = models.DateField(db_index=True)

    # snapshot fields (recommended)
    topic = models.CharField(max_length=200, blank=True, null=True)
    starts_at = models.TimeField(blank=True, null=True)
    ends_at = models.TimeField(blank=True, null=True)
    teacher = models.ForeignKey(Teacher, verbose_name="استاد", on_delete=models.PROTECT, blank=True, null=True)
    number_of_period = models.PositiveSmallIntegerField(blank=True, null=True)

    course_link = models.URLField(null=True, blank=True, verbose_name="لینک کلاس")

    class Meta:
        unique_together = ("series", "original_date")
        verbose_name = "تغییر تاریخ یک جلسه"
        verbose_name_plural = "تغییر تاریخ جلسات"
        indexes = [
            models.Index(fields=["series", "new_date"]),
        ]

class CourseNoticeColor(models.Model):
    course = models.ForeignKey(Course, on_delete=models.PROTECT, null=True, blank=True, verbose_name="کلاس")
    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المپیاد")

    bg_color = models.CharField(max_length=7, default="#E3F2FD", verbose_name="رنگ پس‌زمینه")

    class Meta:
        unique_together = ("course", "olympiad")
        verbose_name = "رنگ تقویم"
        verbose_name_plural = "رنگ‌های تقویم"

    def __str__(self):
        return f"{self.course} / {self.olympiad}"
