from django.core.exceptions import ValidationError
from django.db import models
from .storage import ParspackDownloadStorage
from base_models.models import UserTrackedModel
import jdatetime
from django.db.models import Q

PERSIAN_MONTHS = {
    1: "فروردین", 2: "اردیبهشت", 3: "خرداد", 4: "تیر",
    5: "مرداد", 6: "شهریور", 7: "مهر", 8: "آبان",
    9: "آذر", 10: "دی", 11: "بهمن", 12: "اسفند",
}

# Create your models here.
class Olympiad(models.Model):
    name = models.CharField(verbose_name="عنوان")

    class Meta:
        verbose_name = "المپیاد"
        verbose_name_plural = "المپیاد‌ها"
        ordering = ['-id']

    def __str__(self):
        return f"المپیاد {self.name}"

class Course(models.Model):
    name = models.CharField(verbose_name="عنوان")
    semester = models.IntegerField(verbose_name="دوره")
    support_course = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="source_courses", verbose_name="کلاس رفع اشکال",
    )

    def clean(self):
        super().clean()
        if self.pk and self.support_course_id == self.pk:
            raise ValidationError({"__all__": "کلاس نمی‌تواند با خودش مرتبط باشد."})
        # Both staff editors expose the semester but not the existing link.
        if (self.support_course_id and self.support_course.semester != self.semester) or (
            self.pk and self.source_courses.exclude(semester=self.semester).exists()
        ):
            raise ValidationError({"semester": "دوره باید با کلاس‌های مرتبط یکسان باشد."})

    class Meta:
        verbose_name = "کلاس"
        verbose_name_plural = "کلاس‌ها"
        ordering = ['-id']

    def __str__(self):
        return f"{self.name} {self.semester}"

class Session(UserTrackedModel):
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name='sessions', verbose_name='کلاس')
    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, related_name='sessions', verbose_name='المپیاد')
    number_of_session = models.IntegerField(verbose_name="ترتیب جلسه")
    title = models.CharField(verbose_name="عنوان جلسه")
    teacher = models.ForeignKey("accounts.Teacher", verbose_name="استاد", on_delete=models.PROTECT)
    section = models.CharField(verbose_name="مبحث جلسه")
    topic = models.CharField(verbose_name="موضوع جلسه")

    class VideoStatus(models.TextChoices):
        UPLOADED = "uploaded", "ویدیو بارگذاری شده"
        EDITING = "editing", "در حال تدوین"

    video_status = models.CharField(choices=VideoStatus.choices,
                                    default=VideoStatus.EDITING,
                                    verbose_name="وضعیت ویدیو")

    date = models.DateField(verbose_name="تاریخ جلسه")

    lecture_note = models.FileField(
        upload_to='files/',
        storage=ParspackDownloadStorage(),
        null=True, blank=True,
        verbose_name="فایل جزوه"
    )

    lecture_note_not_exist = models.BooleanField(
        verbose_name="جزوه وجود ندارد",
        default=False
    )

    practice = models.FileField(
        upload_to='files/',
        storage=ParspackDownloadStorage(),
        null=True, blank=True,
        verbose_name="فایل تمرین"
    )

    practice_not_exist = models.BooleanField(
        verbose_name="تمرین وجود ندارد",
        default=False
    )

    def shamsi_date(self):
        if self.created_at:
            j = jdatetime.date.fromgregorian(date=self.date)
        month_fa = PERSIAN_MONTHS[j.month]
        return f"{j.day} {month_fa} {j.year}"
    shamsi_date.short_description = "زمان برگزاری"

    class Meta:
        verbose_name = "جلسه"
        verbose_name_plural = "جلسه‌ها"
        constraints = [
            models.UniqueConstraint(
                fields=['course', 'olympiad', 'number_of_session'],
                condition=Q(olympiad__isnull=False),
                name='unique_session_course_olympiad',
                violation_error_message="این ترتیب جلسه برای این کلاس و المپیاد قبلا ثبت شده است."
            ),
            models.UniqueConstraint(
                fields=['course', 'number_of_session'],
                condition=Q(olympiad__isnull=True),
                name='unique_session_course_no_olympiad',
                violation_error_message="این ترتیب جلسه برای این کلاس قبلا ثبت شده است."
            )
        ]
        ordering = ['-number_of_session']

    def __str__(self):
        if self.olympiad:
            return f"{self.title} کلاس {self.course} {self.olympiad}"
        else:
            return f"{self.title} کلاس {self.course}"

class ImportantFile(UserTrackedModel):
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name='importantfiles', verbose_name='کلاس')
    olympiad = models.ForeignKey(Olympiad, on_delete=models.PROTECT, null=True, blank=True, related_name='importantfiles', verbose_name='المپیاد')
    number_of_file = models.IntegerField(verbose_name="شماره فایل")
    title = models.CharField(verbose_name="عنوان فایل")

    file = models.FileField(
        upload_to='files/',
        storage=ParspackDownloadStorage(),
        verbose_name="فایل"
    )

    class Meta:
        verbose_name = "فایل مهم"
        verbose_name_plural = "فایل‌های مهم"
        constraints = [
            models.UniqueConstraint(
                fields=['course', 'olympiad', 'number_of_file'],
                condition=Q(olympiad__isnull=False),
                name='unique_importantfile_course_olympiad',
                violation_error_message="این شماره فایل مهم برای این کلاس و المپیاد قبلا ثبت شده است."
            ),
            models.UniqueConstraint(
                fields=['course', 'number_of_file'],
                condition=Q(olympiad__isnull=True),
                name='unique_importantfile_course_no_olympiad',
                violation_error_message="این شماره فایل مهم برای این کلاس قبلا ثبت شده است."
            )
        ]
        ordering = ['-number_of_file']
