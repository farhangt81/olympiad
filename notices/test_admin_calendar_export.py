from datetime import datetime, time
from io import BytesIO

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from academics.models import Course, Olympiad
from accounts.models import Teacher
from .models import CourseNotice, CourseNoticeException, CourseNoticeMove, CourseNoticeOverride


class AdminCalendarExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reader = User.objects.create_user("calendar-reader", is_staff=True)
        cls.reader.user_permissions.add(Permission.objects.get(codename="view_coursenotice"))
        cls.course = Course.objects.create(name="دوره", semester=1405)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        cls.teacher = Teacher.objects.create(name="مدرس", user=User.objects.create_user("calendar-teacher"))
        cls.calendar = reverse("admin:course_notice_calendar")
        cls.export = reverse("admin:course_notice_calendar_export")

    def setUp(self):
        self.client.force_login(self.reader)

    def series(self, **fields):
        defaults = dict(course=self.course, olympiad=self.subject, teacher=self.teacher, topic="هندسه",
                        starts_at="10:00", ends_at="12:00", start_date="2026-03-21",
                        course_link="https://example.com/class")
        return CourseNotice.objects.create(**(defaults | fields))

    def download(self, **params):
        page = self.client.get(self.calendar, params)
        self.assertContains(page, "خروجی اکسل")
        link = page.context["export_url"]
        self.assertTrue(link.startswith(self.export + "?"))
        self.assertContains(page, link.replace("&", "&amp;"))
        response = self.client.get(link)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("attachment", response["Content-Disposition"])
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertTrue(sheet.sheet_view.rightToLeft)
        values = sheet.values
        headers = next(values)
        return [dict(zip(headers, row)) for row in values]

    def test_day_uses_filters_and_effective_date_across_week_boundaries(self):
        self.series(course=None)
        self.series(olympiad=None)
        self.series(start_date="2026-03-22")
        departed = self.series()
        CourseNoticeMove.objects.create(series=departed, original_date="2026-03-21", new_date="2026-03-28")
        arrived = self.series(start_date="2026-03-10")
        CourseNoticeMove.objects.create(series=arrived, original_date="2026-03-10", new_date="2026-03-21",
                                        topic="=1+1", starts_at="11:00")
        row, = self.download(view="day", date="۲۰۲۶-۰۳-۲۱", course=self.course.pk, olympiad=self.subject.pk)
        self.assertEqual(row["تاریخ شمسی"], "1405/01/01")
        self.assertEqual(row["تاریخ میلادی"], datetime(2026, 3, 21))
        self.assertEqual(row["تاریخ اصلی میلادی"], datetime(2026, 3, 10))
        self.assertEqual(row["شروع"], time(11))
        self.assertEqual(row["وضعیت"], "جابه‌جا شده")
        self.assertEqual(row["لینک کلاس"], "https://example.com/class")
        self.assertEqual(row["مبحث"], "=1+1")
        self.assertEqual(row["شناسه سری"], arrived.pk)

    def test_week_starts_saturday_and_includes_cancellations_and_overrides(self):
        self.series(start_date="2026-03-20")
        cancelled = self.series(repeat_weekly=True)
        CourseNoticeException.objects.create(series=cancelled, date="2026-03-21")
        changed = self.series(start_date="2026-03-27")
        CourseNoticeOverride.objects.create(series=changed, date="2026-03-27", topic="جبر", number_of_period=3)
        first, last = self.download(view="week", week="2026-03-24")
        self.assertEqual(first["وضعیت"], "لغو شده")
        self.assertIsNone(first["لینک کلاس"])
        self.assertEqual(last["وضعیت"], "ویرایش شده")
        self.assertEqual(last["مبحث"], "جبر")
        self.assertEqual(last["تعداد زنگ"], 3)
        self.assertEqual(last["استاد"], self.teacher.name)

    def test_month_exports_all_occurrences_without_neighboring_grid_days(self):
        self.series(start_date="2026-04-21")
        self.series(repeat_weekly=True)
        for i in range(7):
            self.series(start_date="2026-04-20", topic=str(i))
        rows = self.download(view="month", jy=1405, jm=1)
        self.assertEqual([row["تاریخ شمسی"] for row in rows],
                         [f"1405/01/{day:02d}" for day in (1, 8, 15, 22, 29)] + ["1405/01/31"] * 7)

    def test_jalali_year_boundary_with_arabic_month_and_year(self):
        self.series(start_date="2026-03-20")
        self.series(start_date="2026-03-21")
        row, = self.download(view="month", jy="١٤٠٤", jm="١٢")
        self.assertEqual(row["تاریخ شمسی"], "1404/12/29")

    def test_requires_admin_and_model_read_permission(self):
        query = {"view": "day", "date": "2026-03-21"}
        self.client.logout()
        self.assertEqual(self.client.get(self.export, query).status_code, 302)
        staff = User.objects.create_user("other-staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.export, query).status_code, 403)
        staff.user_permissions.add(Permission.objects.get(codename="change_coursenotice"))
        self.assertEqual(self.client.get(self.export, query).status_code, 200)
        self.assertEqual(self.client.post(self.export, query).status_code, 405)

    def test_bad_filter_or_period_does_not_export_other_records(self):
        for query in ("view=day", "view=day&date=bad", "view=month&jy=1405&jm=13",
                      "view=week&week=2026-03-21&course=bad", "view=week&week=2026-03-21&course=1&course=",
                      "view=day&date=2026-03-21&olympiad_id=7"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(self.export + "?" + query).status_code, 400)
