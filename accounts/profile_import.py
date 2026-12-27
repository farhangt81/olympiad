from collections import defaultdict
from contextlib import closing
from io import BytesIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.http import FileResponse
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from academics.models import Course, Olympiad
from olympiad.digits import ascii_digits, digit_variants
from .models import Profile
from .record_identity import clean_identifier, insert_new_logins, matching_username, new_record_login


HEADERS = ("نام", "نام خانوادگی", "کد ملی", "المپیاد", "دوره", "پایه", "رشته تحصیلی", "جنسیت",
           "شماره موبایل", "موبایل اولیا", "شهر و استان", "نام مدرسه", "نوع مدرسه", "سال", "جیمیل")
REQUIRED = ("کد ملی", "دوره", "سال", "المپیاد")
TEXT_FIELDS = {"نام": "first_name", "نام خانوادگی": "last_name", "پایه": "grade", "رشته تحصیلی": "education",
               "نام مدرسه": "school", "نوع مدرسه": "school_type", "جیمیل": "gmail"}
MAX_ROWS = 5000


class ImportProblem(Exception):
    def __init__(self, detail, errors=None, status=400):
        super().__init__(detail)
        self.detail = detail
        self.errors = errors or []
        self.status = status


def can_import(user):
    return user.is_active and user.is_staff and user.has_perms(("accounts.add_profile", "accounts.change_profile"))


def workbook_template():
    book = Workbook()
    sheet = book.active
    sheet.title = "دانش‌پژوهان"
    sheet.sheet_view.rightToLeft = True
    sheet.append(HEADERS)
    for cell in sheet[1]:
        column = sheet.column_dimensions[cell.column_letter]
        column.width = 20
        if cell.value in ("کد ملی", "شماره موبایل", "موبایل اولیا"):
            column.number_format = "@"
    content = BytesIO()
    book.save(content)
    book.close()
    content.seek(0)
    return FileResponse(content, as_attachment=True, filename="student-profiles.xlsx",
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def identifier(value, width):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < 0 or value != int(value):
            raise ValidationError("شناسه باید فقط شامل رقم باشد.")
        return clean_identifier(str(int(value)).zfill(width), width)
    return clean_identifier(value, width)


def read_row(cells, columns):
    values = {}
    for header, index in columns.items():
        if index >= len(cells):
            continue
        cell = cells[index]
        if cell.data_type in ("f", "e"):
            raise ValidationError(f"ستون {header} باید مقدار ثابت و معتبر داشته باشد.")
        if cell.value is not None and str(cell.value).strip():
            value = cell.value
            values[header] = int(value) if isinstance(value, float) and value.is_integer() else value
    if not values:
        return None
    code = identifier(values.get("کد ملی"), 10)
    course = str(values.get("دوره", "")).strip()
    if not course:
        raise ValidationError("نام دوره الزامی است.")
    year = str(values.get("سال", "")).strip()
    if not year.isdecimal() or len(year) > 5 or int(year) > 32767:
        raise ValidationError("سال دوره باید عدد صحیح معتبر باشد.")
    attrs = {field: str(values[header]).strip() for header, field in TEXT_FIELDS.items() if header in values}
    if "gmail" in attrs:
        attrs["gmail"] = ascii_digits(attrs["gmail"])
    for header, field in (("شماره موبایل", "mobile_number"), ("موبایل اولیا", "parent_mobile_number")):
        if header in values:
            value = values[header]
            if isinstance(value, str):
                attrs[field] = ascii_digits(value.strip())
                continue
            try:
                attrs[field] = identifier(value, 11)
            except ValidationError as exc:
                raise ValidationError(f"ستون {header} باید شمارهٔ ۱۱ رقمی باشد.") from exc
    if "جنسیت" in values:
        gender = str(values["جنسیت"]).strip()
        genders = {"0": "دختر", "1": "پسر", "2": "دختر", "دختر": "دختر", "پسر": "پسر"}
        if gender.isdecimal():
            gender = str(int(gender))
        if gender not in genders:
            raise ValidationError("جنسیت باید پسر، دختر یا کد ۰، ۱، ۲ باشد.")
        attrs["gender"] = genders[gender]
    if "شهر و استان" in values:
        parts = str(values["شهر و استان"]).replace(",", "،").split("،", 1)
        for key, part in zip(("province", "city"), parts):
            text = part.strip()
            if key == "province":
                text = text.removeprefix("استان ").strip()
            if text:
                attrs[key] = text
    attrs["year"] = int(year)
    for key, value in attrs.items():
        field = Profile._meta.get_field(key)
        try:
            field.clean(value, None)
        except ValidationError as exc:
            raise ValidationError(f"{field.verbose_name}: {' '.join(exc.messages)}") from exc
    return code, course, str(values.get("المپیاد", "")).strip(), attrs


def read_workbook(upload):
    if upload is None:
        raise ImportProblem("فایل اکسل را انتخاب کنید.")
    if upload.size > 8 * 1024 * 1024:
        raise ImportProblem("حجم فایل باید حداکثر ۸ مگابایت باشد.")
    rows, errors = [], []
    try:
        with ZipFile(upload) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 48 * 1024 * 1024:
                raise ImportProblem("حجم محتوای فایل اکسل بیش از حد مجاز است.")
        upload.seek(0)
        with closing(load_workbook(upload, read_only=True, keep_links=False)) as book:
            if not book.worksheets:
                raise ImportProblem("فایل باید یک کاربرگ داشته باشد.")
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            records = sheet.iter_rows()
            headers = [str(c.value or "").strip() for c in next(records, ())]
            columns = {}
            for index, name in enumerate(headers):
                if name in HEADERS:
                    if name in columns:
                        raise ImportProblem(f"ستون {name} بیش از یک بار آمده است.")
                    columns[name] = index
            missing = [key for key in REQUIRED if key not in columns]
            if missing:
                raise ImportProblem("ستون‌های الزامی یافت نشدند: " + "، ".join(missing))
            for number, cells in enumerate(records, start=2):
                if number > MAX_ROWS + 1:
                    raise ImportProblem("هر فایل می‌تواند حداکثر ۵۰۰۰ ردیف داده داشته باشد.")
                try:
                    row = read_row(cells, columns)
                    if row:
                        rows.append((number, *row))
                except ValidationError as exc:
                    errors.append({"row": number, "message": " ".join(exc.messages)})
    except (BadZipFile, InvalidFileException, KeyError, ValueError, TypeError, IndexError, OSError, EOFError,
            ParseError, SyntaxError, OverflowError, RuntimeError, ZlibError) as exc:
        raise ImportProblem("فایل خوانده نشد. یک فایل معتبر با قالب xlsx انتخاب کنید.") from exc
    if not rows and not errors:
        raise ImportProblem("کاربرگ ردیف داده ندارد.")
    return rows, errors


def single_match(items, label):
    if not items:
        raise ValidationError(f"{label} یافت نشد.")
    if len(items) != 1:
        raise ValidationError(f"چند {label} منطبق یافت شد. ابتدا رکوردهای تکراری را بررسی کنید.")
    return items[0]


@transaction.atomic
def apply_rows(rows, errors, actor):
    # Lock logins in stable order, shared with the single-record membership writer.
    codes = sorted({variant for row in rows for variant in digit_variants(row[1])})
    accounts = get_user_model().objects.only("pk", "username").select_for_update().order_by("username")
    users = accounts.in_bulk(codes, field_name="username")
    profiles = defaultdict(list)
    ids = sorted(user.pk for user in users.values())
    for start in range(0, len(ids), 500):
        existing = Profile.objects.select_for_update().filter(user_id__in=ids[start:start + 500]).order_by("pk")
        for profile in existing:
            profiles[profile.user_id, profile.course_id, profile.olympiad_id].append(profile)
    courses, subjects = defaultdict(list), defaultdict(list)
    for course in Course.objects.all():
        courses[course.name, course.semester].append(course.pk)
    for subject in Olympiad.objects.all():
        subjects[subject.name].append(subject.pk)

    seen, created, updated = {}, [], []
    pending = {}
    unchanged = 0
    for number, code, name, subject, attrs in rows:
        try:
            code = matching_username(code, users)
            semester = attrs["year"]
            matches = courses.get((name, semester)) or courses.get((name.split(" المپیاد", 1)[0].strip(), semester))
            course_id = single_match(matches, "کلاس در این سال")
            subject_id = None
            if subject:
                short = subject.replace("طلاگیری ", "").replace("المپیاد ", "").strip()
                subject_id = single_match(subjects.get(subject) or subjects.get(short), "المپیاد")
            # Use the resolved login name until new students have primary keys.
            key = (code, course_id, subject_id)
            if key in seen:
                raise ValidationError(f"این عضویت در ردیف {seen[key]} نیز آمده است.")
            seen[key] = number
            user = users.get(code)
            existing = profiles.get((user.pk, course_id, subject_id)) if user else None
            if not existing:
                if user is None:
                    if code not in pending:
                        pending[code] = new_record_login(Profile, code)
                    user = pending[code]
                created.append(Profile(user=user, course_id=course_id, olympiad_id=subject_id,
                                       national_code=code, **attrs))
                continue
            profile = single_match(existing, "پروندهٔ دانش‌پژوه")
            if profile.national_code != code:
                raise ValidationError("کد ملی پرونده با شناسهٔ حساب منطبق نیست.")
            changed = [field for field, value in attrs.items() if getattr(profile, field) != value]
            if changed:
                for field in changed:
                    setattr(profile, field, attrs[field])
                updated.append((profile, changed))
            else:
                unchanged += 1
        except ValidationError as exc:
            errors.append({"row": number, "message": " ".join(exc.messages)})
    if errors:
        raise ImportProblem("هیچ تغییری ثبت نشد. ردیف‌های زیر را بررسی کنید.", sorted(errors, key=lambda e: e["row"]))

    # Validate the entire workbook before hashing passwords or writing accounts.
    insert_new_logins([pending[code] for code in sorted(pending)])
    Profile.objects.bulk_create(created)
    for profile, fields in updated:
        profile.save(update_fields=fields)
    for records, flag in ((created, ADDITION), ([p for p, _ in updated], CHANGE)):
        if records:
            LogEntry.objects.log_actions(user_id=actor.pk, queryset=records, action_flag=flag, change_message="ورود از اکسل")
    return {"created": len(created), "updated": len(updated), "unchanged": unchanged}


def import_profiles(upload, actor):
    rows, errors = read_workbook(upload)
    try:
        return apply_rows(rows, errors, actor)
    except IntegrityError as exc:
        raise ImportProblem("رکوردهای مرتبط تغییر کرده‌اند. داده‌ها را بررسی و فایل را دوباره ارسال کنید.", status=409) from exc
    except OperationalError as exc:
        cause = exc.__cause__
        if "locked" in str(exc).lower() or getattr(cause, "sqlstate", None) in ("40001", "40P01"):
            raise ImportProblem("تغییر هم‌زمان رخ داد. فایل را دوباره ارسال کنید.", status=409) from exc
        raise
