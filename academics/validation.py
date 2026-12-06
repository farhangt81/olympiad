import jdatetime


def parse_jalali_date(value):
    """Parse the staff form's year/month/day, including Persian digits."""
    year, month, day = map(int, value.strip().split("/"))
    return jdatetime.date(year, month, day).togregorian()


def format_jalali_date(value):
    return jdatetime.date.fromgregorian(date=value).strftime("%Y/%m/%d")
