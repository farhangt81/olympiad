from datetime import date
from html import unescape
from io import BytesIO
import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from accounts.models import Teacher
from .admin import ImportantFileAdmin
from .models import Course, ImportantFile, Olympiad, Session


class MaterialAdminExcelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("reviewer", is_staff=True)
        cls.course = Course.objects.create(name="دوره مقدماتی", semester=1404)
        cls.other = Course.objects.create(name="دوره دیگر", semester=1404)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        cls.teacher = Teacher.objects.create(name="مدرس نمونه", user=User.objects.create_user("teacher"))

    def setUp(self):
        self.client.force_login(self.staff)
        self.sessions = reverse("admin:academics_session_export_excel")
        self.files = reverse("admin:academics_importantfile_export_excel")

    def grant(self, *permissions):
        self.staff.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="academics", codename__in=permissions,
        ))

    def download(self, model, query):
        page = self.client.get(reverse(f"admin:academics_{model}_changelist"), query)
        self.assertContains(page, "خروجی اکسل")
        href = unescape(re.search(r'href="([^"]+export\.xlsx[^"]*)"', page.content.decode())[1])
        parsed = urlsplit(href)
        self.assertEqual(parsed.path, reverse(f"admin:academics_{model}_export_excel"))
        self.assertEqual(parse_qs(parsed.query), {k: [str(v)] for k, v in query.items() if k != "p"})
        response = self.client.get(href)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("attachment", response["Content-Disposition"])
        workbook = load_workbook(BytesIO(response.content))
        self.addCleanup(workbook.close)
        sheet = workbook.active
        self.assertTrue(sheet.sheet_view.rightToLeft)
        return sheet

    def test_sessions_search_and_attachment_filters(self):
        self.grant("view_session")
        values = dict(course=self.course, olympiad=self.subject, teacher=self.teacher, title="درس",
                      date=date(2025, 3, 21), topic="مثلث", lecture_note="files/note.pdf",
                      video_status=Session.VideoStatus.UPLOADED, practice_not_exist=True)
        for number, overrides in enumerate([
            {}, {"topic": "مربع"}, {"lecture_note": ""}, {"practice": "files/other.pdf"},
            {"course": self.other}, {"olympiad": None}, {"video_status": Session.VideoStatus.EDITING},
        ], 1):
            Session.objects.create(number_of_session=number, **{**values, **overrides})
        sheet = self.download("session", {
            "q": "مثلث", "course__id__exact": self.course.pk, "olympiad__id__exact": self.subject.pk,
            "lecture_note": "has_file", "practice": "no_file", "video_status__exact": "uploaded",
        })
        headers, row = sheet.values
        cells = dict(zip(headers, row))
        self.assertEqual(cells["ترتیب جلسه"], 1)
        self.assertEqual(cells["تاریخ جلسه (شمسی)"], "1404/01/01")
        self.assertEqual(cells["استاد"], self.teacher.name)
        self.assertTrue(cells["لینک جزوه"].endswith("/files/note.pdf"))
        self.assertIsNone(cells["لینک تمرین"])
        self.assertTrue(cells["تمرین وجود ندارد"])

    @patch.object(ImportantFileAdmin, "list_per_page", 1)
    def test_files_all_matching_pages_preserve_sort_and_literal_text(self):
        self.grant("change_importantfile")
        values = dict(course=self.course, title="=1+1", file="files/sheet.pdf")
        for number, overrides in enumerate([{}, {}, {"title": "other"}, {"course": self.other}], 1):
            ImportantFile.objects.create(number_of_file=number, **{**values, **overrides})
        sheet = self.download("importantfile", {
            "course__id__exact": self.course.pk, "q": "1+1", "o": "0", "p": "2",
        })
        self.assertEqual([row[0].value for row in sheet.iter_rows(min_row=2)], [1, 2])
        self.assertEqual(sheet["B2"].value, "=1+1")
        self.assertEqual(sheet["B2"].data_type, "s")
        self.assertIsNone(sheet["E2"].value)
        self.assertTrue(sheet["F2"].value.endswith("/files/sheet.pdf"))

    def test_permissions_are_model_specific_and_get_only(self):
        self.grant("add_session", "view_importantfile")
        self.assertEqual(self.client.get(self.sessions).status_code, 403)
        self.assertEqual(self.client.post(self.files).status_code, 405)
        self.assertEqual(self.client.get(self.files).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(self.files).status_code, 302)

    def test_invalid_queries_cannot_fall_back_to_an_unfiltered_download(self):
        self.grant("view_session", "view_importantfile")
        for url, params in [
            (self.sessions, {"lecture_note": "unknown"}),
            (self.files, {"course__id__exact": "invalid"}),
            (self.files, {"bogus_filter": "1"}),
            (self.sessions, {"e": "1"}),
        ]:
            with self.subTest(params=params):
                self.assertEqual(self.client.get(url, params).status_code, 400)
