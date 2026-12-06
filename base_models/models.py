from django.db import models
from django.conf import settings
from django.utils import timezone
import jdatetime

# Create your models here.

class UserTrackedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="زمان ایجاد")
    updated_at = models.DateTimeField(auto_now=True, db_index=True, verbose_name="زمان بروز رسانی")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="%(app_label)s_%(class)s_created",
        verbose_name="ایجادکننده",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="%(app_label)s_%(class)s_updated",
        verbose_name="آخرین ویرایشگر",
    )

    def shamsi_created_at(self):
        if self.created_at:
            dt_local = timezone.localtime(self.created_at)
            jdate = jdatetime.datetime.fromgregorian(date=dt_local)
            return jdate.strftime("%H:%M:%S %Y/%m/%d")
        return "-"
    shamsi_created_at.short_description = "زمان ایجاد"

    def shamsi_updated_at(self):
        if self.updated_at:
            dt_local = timezone.localtime(self.updated_at)
            jdate = jdatetime.datetime.fromgregorian(date=dt_local)
            return jdate.strftime("%H:%M:%S %Y/%m/%d")
        return "-"
    shamsi_updated_at.short_description = "زمان بروز رسانی"

    class Meta:
        abstract = True
