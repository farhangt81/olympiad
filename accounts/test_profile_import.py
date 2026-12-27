from io import BytesIO
from unittest.mock import patch

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from academics.models import Course, Olympiad
from .models import Profile
from .profile_import import HEADERS


COLUMNS = ["کد ملی", "دوره", "سال", "المپیاد", "نام", "شماره موبایل", "جیمیل"]


def workbook(rows, columns=COLUMNS):
    book = Workbook()
    sheet = book.active
    sheet.append(columns)
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    book.save(stream)
    book.close()
    return SimpleUploadedFile("students.xlsx", stream.getvalue())


class ProfileImportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = User.objects.create_user("registrar", is_staff=True)
        cls.student = User.objects.create_user("0012345678", password="old-password")
        cls.course = Course.objects.create(name="کمپ", semester=1404)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        cls.url = reverse("staff-profile-import")
        cls.legacy = reverse("admin:profile_upload_excel")

    def setUp(self):
        self.client = APIClient()
        self.client.force_login(self.actor)
        self.actor.user_permissions.set(Permission.objects.filter(
            content_type__app_label="accounts", codename__in=("add_profile", "change_profile")))
        self.row = [self.student.username, self.course.name, "۱۴۰۴", self.subject.name, "علی", 9121234567, "a@example.test"]

    def post(self, rows, columns=COLUMNS):
        return self.client.post(self.url, {"file": workbook(rows, columns)}, format="multipart")

    def test_local_digits_in_spreadsheet_match_existing_login(self):
        row = ["۰۰١٢۳۴٥٦۷۸", self.course.name, "١۴٠۴", self.subject.name, "علی", "۰۹١٢۱۲۳٤۵٦۷"]
        response = self.post([row])
        self.assertEqual(response.status_code, 200, response.data)
        profile = Profile.objects.get()
        self.assertEqual((profile.user, profile.national_code, profile.mobile_number),
                         (self.student, self.student.username, "09121234567"))

    def test_new_student_gets_one_login_across_memberships_and_retries(self):
        code = "0098765432"
        # Excel may strip leading zeros or store a mix of Persian and Arabic digits.
        rows = [["۰۰٩٨۷۶٥٤۳۲", *self.row[1:]], [98765432, self.course.name, 1404, None]]
        response = self.post(rows)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json(), {"created": 2, "updated": 0, "unchanged": 0})
        account = User.objects.get(username=code)
        self.assertTrue(account.is_active)
        self.assertFalse(account.is_staff or account.is_superuser)
        self.assertNotEqual(account.password, code)
        self.assertTrue(APIClient().login(username=code, password=code))
        self.assertEqual(Profile.objects.filter(user=account, national_code=code).count(), 2)

        account.set_password("changed-by-student")
        account.save(update_fields=["password"])
        self.assertEqual(self.post(rows).json(), {"created": 0, "updated": 0, "unchanged": 2})
        account.refresh_from_db()
        self.assertTrue(account.check_password("changed-by-student"))
        self.assertEqual(User.objects.count(), 3)

    def test_upsert_preserves_credentials_and_blank_fields_and_retry_is_a_noop(self):
        general = [12345678, "کمپ المپیاد ریاضی", 1404, None, "یک", "09121234567", None]
        response = self.post([self.row, general])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json(), {"created": 2, "updated": 0, "unchanged": 0})
        profile = Profile.objects.get(olympiad=self.subject)
        self.assertEqual((profile.user_id, profile.national_code, profile.mobile_number),
                         (self.student.pk, "0012345678", "09121234567"))
        self.row[3:] = ["طلاگیری المپیاد ریاضی", "نام جدید", "", None]
        self.assertEqual(self.post([self.row]).json(), {"created": 0, "updated": 1, "unchanged": 0})
        self.assertEqual(self.post([self.row, general]).json(), {"created": 0, "updated": 0, "unchanged": 2})
        profile.refresh_from_db()
        self.assertEqual((profile.first_name, profile.gmail, profile.mobile_number), ("نام جدید", "a@example.test", "09121234567"))
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("user_id", "action_flag")),
                         [(self.actor.pk, ADDITION), (self.actor.pk, ADDITION), (self.actor.pk, CHANGE)])
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password("old-password"))
        self.assertEqual(User.objects.count(), 2)

    def test_bad_rows_block_whole_workbook_and_report_excel_row_numbers(self):
        existing = Profile.objects.create(user=self.student, course=self.course, olympiad=self.subject,
                                          national_code=self.student.username, first_name="قدیم")
        data = [self.row, [self.student.username, "کمپ", 1404, None], [], ["0099999999", "کمپ", 1404, None],
                [self.student.username, "کمپ", 1405, None], [self.student.username, "کمپ", 1404, "ناشناخته"],
                [*self.row[:6], "invalid-email"]]
        response = self.post(data)
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual([err["row"] for err in response.json()["errors"]], [6, 7, 8])
        self.assertNotContains(response, "0099999999", status_code=400)
        existing.refresh_from_db()
        self.assertEqual(existing.first_name, "قدیم")
        self.assertEqual(Profile.objects.count(), 1)
        self.assertEqual(User.objects.count(), 2)
        self.assertFalse(LogEntry.objects.exists())

    def test_duplicate_rows_ambiguous_enrollments_and_catalog_names(self):
        new_row = ["0099999999", *self.row[1:]]
        response = self.post([new_row, [99999999, *self.row[1:]]])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"][0]["row"], 3)
        for _ in range(2):
            Profile.objects.create(user=self.student, course=self.course, olympiad=self.subject, national_code=self.student.username)
        self.assertEqual(self.post([new_row, self.row]).status_code, 400)
        second = Course.objects.create(name=self.course.name, semester=self.course.semester)
        self.assertIn("کلاس", self.post([new_row]).json()["errors"][0]["message"])
        second.delete()
        Olympiad.objects.create(name=self.subject.name)
        self.assertIn("المپیاد", self.post([new_row]).json()["errors"][0]["message"])
        self.assertEqual(Profile.objects.count(), 2)
        self.assertEqual(User.objects.count(), 2)
        self.assertFalse(LogEntry.objects.exists())

    def test_ambiguous_legacy_usernames_do_not_create_another_login(self):
        User.objects.create_user("۰۰۹۹۹۹۹۹۹۹")
        User.objects.create_user("٠٠٩٩٩٩٩٩٩٩")
        response = self.post([["0099999999", *self.row[1:]]])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"][0]["row"], 2)
        self.assertFalse(User.objects.filter(username="0099999999").exists())
        self.assertFalse(Profile.objects.exists())

    def test_complete_legacy_layout_and_permuted_headers(self):
        values = ["نام", "خانوادگی", "0012345678", "طلاگیری ریاضی", "کمپ المپیاد ریاضی", 10, "ریاضی",
                  1, 9121111111, "09122222222", "استان تهران، تهران", "مدرسه", "دولتی", 1404, "a@example.test"]
        response = self.post([list(reversed(values))], list(reversed(HEADERS)))
        self.assertEqual(response.status_code, 200, response.data)
        p = Profile.objects.get()
        self.assertEqual((p.grade, p.education, p.gender, p.province, p.city), ("10", "ریاضی", "پسر", "تهران", "تهران"))
        self.assertEqual((p.school, p.school_type, p.parent_mobile_number), ("مدرسه", "دولتی", "09122222222"))
        self.assertEqual(self.post([values], HEADERS).json()["unchanged"], 1)

    def test_workbook_format_template_and_classic_parity(self):
        tmpl = self.client.get(self.url)
        self.assertEqual(tmpl.status_code, 200)
        book = load_workbook(BytesIO(b"".join(tmpl.streaming_content)))
        self.assertEqual(tuple(cell.value for cell in book.active[1]), HEADERS)
        book.close()
        for upload in [SimpleUploadedFile("bad.xlsx", b"broken"), workbook([]), workbook([], ["نام"]),
                       workbook([self.row], COLUMNS + ["نام"]), workbook([[*self.row[:4], "=1+1"]])]:
            self.assertEqual(self.client.post(self.url, {"file": upload}, format="multipart").status_code, 400)
        self.assertEqual(self.client.post(self.url, {}, format="multipart").status_code, 400)
        response = self.client.post(self.legacy, {"file": workbook([self.row])}, format="multipart")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.post([self.row]).json()["unchanged"], 1)

    def test_classic_import_creates_login_only_after_whole_workbook_passes(self):
        row = ["0099999999", *self.row[1:]]
        invalid = [self.student.username, self.course.name, 1404, "ناشناخته"]
        response = self.client.post(self.legacy, {"file": workbook([row, invalid])}, format="multipart")
        self.assertContains(response, "ردیف 3")
        self.assertFalse(User.objects.filter(username=row[0]).exists())
        self.assertFalse(Profile.objects.exists())
        response = self.client.post(self.legacy, {"file": workbook([row])}, format="multipart")
        self.assertEqual(response.status_code, 302)
        profile = Profile.objects.get()
        self.assertEqual((profile.user.username, profile.national_code), (row[0], row[0]))
        self.assertTrue(profile.user.check_password(row[0]))

    def test_permissions_and_csrf(self):
        row = ["0099999999", *self.row[1:]]
        for roles in [("view_profile",), ("add_profile",), ("change_profile",)]:
            self.actor.user_permissions.set(Permission.objects.filter(content_type__app_label="accounts", codename__in=roles))
            self.assertEqual(self.post([row]).status_code, 403)
            self.assertEqual(self.client.post(self.legacy, {"file": workbook([row])}, format="multipart").status_code, 403)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.client.get(self.legacy).status_code, 403)
        self.actor.user_permissions.set(Permission.objects.filter(content_type__app_label="accounts",
                                                                 codename__in=("add_profile", "change_profile")))
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.actor)
        self.assertEqual(client.post(self.url, {"file": workbook([row])}, format="multipart").status_code, 403)
        self.assertFalse(User.objects.filter(username=row[0]).exists())
        token = client.get(reverse("session_info")).json()["csrfToken"]
        self.assertEqual(client.post(self.url, {"file": workbook([self.row])}, format="multipart",
                                     HTTP_X_CSRFTOKEN=token).status_code, 200)
        client.force_login(self.student)
        self.assertEqual(client.get(self.url).status_code, 403)

    def test_failure_during_audit_rolls_back_creates_and_updates(self):
        old = Profile.objects.create(user=self.student, course=self.course, national_code=self.student.username,
                                     first_name="قدیم")
        general = [self.student.username, "کمپ", 1404, None, "به‌روز"]
        new_row = ["0099999999", *self.row[1:]]
        with patch.object(LogEntry.objects, "log_actions", side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                self.post([new_row, general])
        self.assertFalse(User.objects.filter(username=new_row[0]).exists())
        old.refresh_from_db()
        self.assertEqual(old.first_name, "قدیم")
        self.assertEqual(Profile.objects.count(), 1)
        self.assertEqual(self.post([self.row, general]).json(), {"created": 1, "updated": 1, "unchanged": 0})
