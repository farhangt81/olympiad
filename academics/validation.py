import jdatetime
from rest_framework import serializers


def parse_jalali_date(value):
    """Parse the staff form's year/month/day, including Persian digits."""
    year, month, day = map(int, value.strip().split("/"))
    return jdatetime.date(year, month, day).togregorian()


def format_jalali_date(value):
    return jdatetime.date.fromgregorian(date=value).strftime("%Y/%m/%d")


class JalaliDateField(serializers.Field):
    def to_internal_value(self, value):
        try:
            return parse_jalali_date(str(value))
        except (ValueError, OverflowError) as exc:
            raise serializers.ValidationError("تاریخ شمسی معتبر وارد کنید (مثال: ۱۴۰۴/۰۷/۰۱).") from exc

    def to_representation(self, value):
        return format_jalali_date(value)
