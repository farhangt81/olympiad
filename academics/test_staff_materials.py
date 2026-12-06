from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import Profile, Teacher
from .models import Course, ImportantFile, Olympiad, Session
from .storage import ParspackDownloadStorage


class FakeFTP:
    """Exercise the real upload/storage code with files under an isolated temporary directory."""
    def __init__(self):
        self.path = self
        self.fail_suffix = None

    def makedirs(self, path, exist_ok):
        Path(path).mkdir(parents=True, exist_ok=exist_ok)

    def exists(self, path):
        return Path(path).exists()

    def open(self, path, mode):
        if self.fail_suffix and path.endswith(self.fail_suffix):
            Path(path).write_bytes(b"partial")
            raise OSError("test storage outage")
        return Path(path).open(mode)

    def remove(self, path):
        Path(path).unlink()


class StaffMaterialsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("staff", is_staff=True)
        cls.course = Course.objects.create(name="دوره", semester=1404)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        cls.teacher = Teacher.objects.create(name="مدرس", user=User.objects.create_user("teacher"), olympiad=cls.subject)
        cls.student = User.objects.create_user("student")
        Profile.objects.create(user=cls.student, course=cls.course, olympiad=cls.subject, national_code="0000000001")

    def setUp(self):
        self.client = APIClient()
        self.client.force_login(self.staff)
        self.directory = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(PARSPACK_FTP_DIR=self.directory))
        self.ftp = FakeFTP()
        self.enterContext(patch.object(ParspackDownloadStorage, "_connect", return_value=nullcontext(self.ftp)))
        self.sessions = reverse("staff-session-list")
        self.files = reverse("staff-importantfile-list")
        self.lesson = {"course": self.course.pk, "olympiad": self.subject.pk, "teacher": self.teacher.pk,
                       "title": "درس", "date_jalali": "۱۴۰۴/۰۱/۰۱", "number_of_session": "۲",
                       "section": "هندسه", "topic": "مثلث"}
        self.handout = {"course": self.course.pk, "number_of_file": 1, "title": "فایل"}

    def grant(self, *permissions):
        self.staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="academics",
                                                                 codename__in=permissions))

    def materials(self):
        client = APIClient()
        client.force_login(self.student)
        return client.get(reverse("materials_api")).json()["groups"]

    def upload(self, name="sheet.pdf", content=b"original"):
        return SimpleUploadedFile(name, content, content_type="application/pdf")

    def stored_files(self):
        return sorted(p.relative_to(self.directory).as_posix() for p in Path(self.directory).rglob("*") if p.is_file())

    def test_file_lifecycle_old_reference_and_order(self):
        self.grant("add_importantfile", "change_importantfile", "delete_importantfile")
        response = self.client.post(self.files, {**self.handout, "file": self.upload()}, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        row = ImportantFile.objects.get()
        old = row.file.name
        detail = reverse("staff-importantfile-detail", args=[row.pk])
        self.assertEqual(row.created_by, self.staff)
        duplicate = self.client.post(self.files, {**self.handout, "file": self.upload()}, format="multipart")
        self.assertIn("number_of_file", duplicate.json())
        self.assertEqual(self.stored_files(), [old])
        self.assertEqual(self.client.patch(detail, {"title": "جدید"}, format="json").status_code, 200)
        row.refresh_from_db()
        self.assertEqual(row.file.name, old)
        replacement = self.client.patch(detail, {"file": self.upload(content=b"new")}, format="multipart")
        self.assertEqual(replacement.status_code, 200, replacement.data)
        row.refresh_from_db()
        self.assertNotEqual(row.file.name, old)
        self.assertEqual(Path(self.directory, old).read_bytes(), b"original")
        self.assertEqual(Path(self.directory, row.file.name).read_bytes(), b"new")
        self.assertEqual(self.materials()[0]["files"][0]["url"], row.file.url)
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(self.materials(), [])
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("action_flag", flat=True)),
                         [ADDITION, CHANGE, CHANGE, DELETION])

    def test_session_attachments_dates_teacher_scope_and_duplicate(self):
        self.grant("add_session", "change_session", "delete_session")
        other = Teacher.objects.create(user=self.staff, name="دیگر")
        listing = self.client.get(reverse("staff-session-teachers"), {"olympiad": self.subject.pk}).json()["results"]
        self.assertEqual(listing, [{"id": self.teacher.pk, "name": self.teacher.name}])
        for payload, field in [({"teacher": other.pk}, "teacher"), ({"date_jalali": "۱۴۰۴/۱۳/۹۹"}, "date_jalali"),
                               ({"created_by": self.student.pk}, "created_by")]:
            result = self.client.post(self.sessions, {**self.lesson, **payload}, format="multipart")
            self.assertEqual(result.status_code, 400)
            self.assertIn(field, result.json())
        result = self.client.post(self.sessions, {**self.lesson, "lecture_note": self.upload(),
                                                  "practice_not_exist": "true"}, format="multipart")
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.json()["date"], "2025-03-21")
        session = Session.objects.get()
        detail = reverse("staff-session-detail", args=[session.pk])
        self.assertEqual(session.number_of_session, 2)
        self.assertEqual(self.client.get(self.sessions, {"lecture_note": "available", "search": "مثلث"}).json()["count"], 1)
        self.assertEqual(self.client.get(self.sessions, {"practice": "available"}).json()["count"], 0)
        self.assertEqual(self.client.post(self.sessions, self.lesson, format="json").status_code, 400)
        item = self.materials()[0]["sessions"][0]
        self.assertEqual(item["lectureNote"]["status"], "available")
        self.assertEqual(item["practice"]["status"], "unavailable")
        result = self.client.patch(detail, {"lecture_note": "", "lecture_note_not_exist": "false",
                                            "practice": self.upload("practice.pdf")}, format="multipart")
        self.assertEqual(result.status_code, 200, result.data)
        item = self.materials()[0]["sessions"][0]
        self.assertEqual(item["practice"]["status"], "available")
        self.assertEqual(item["lectureNote"]["status"], "pending")
        self.assertEqual(self.client.delete(detail).status_code, 204)

    def test_partial_upload_failure_restores_old_files_and_audit(self):
        self.grant("add_session", "change_session")
        result = self.client.post(self.sessions, {**self.lesson, "lecture_note": self.upload()}, format="multipart")
        self.assertEqual(result.status_code, 201, result.data)
        session = Session.objects.get()
        old = session.lecture_note.name
        self.ftp.fail_suffix = "fail.pdf"
        result = self.client.patch(reverse("staff-session-detail", args=[session.pk]), {
            "lecture_note": self.upload(content=b"replace"), "practice": self.upload("fail.pdf"), "title": "changed"
        }, format="multipart")
        self.assertEqual(result.status_code, 503)
        self.assertEqual(self.stored_files(), [old])
        self.assertEqual(Path(self.directory, old).read_bytes(), b"original")
        session.refresh_from_db()
        self.assertEqual((session.title, session.lecture_note.name, bool(session.practice)), ("درس", old, False))
        self.assertEqual(LogEntry.objects.count(), 1)
        self.ftp.fail_suffix = None
        self.assertEqual(self.client.patch(reverse("staff-session-detail", args=[session.pk]),
                                           {"practice": self.upload("fail.pdf")}, format="multipart").status_code, 200)

    def test_permissions_csrf_and_existing_file_required(self):
        self.grant("view_session", "add_importantfile")
        self.assertEqual(self.client.get(self.sessions).status_code, 200)
        self.assertEqual(self.client.get(reverse("teacher-autocomplete")).status_code, 200)
        self.assertEqual(self.client.post(self.sessions, self.lesson, format="multipart").status_code, 403)
        self.assertEqual(self.client.get(self.files).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff-importantfile-choices")).status_code, 200)
        self.assertEqual(self.client.post(self.files, self.handout, format="multipart").status_code, 400)
        protected = APIClient(enforce_csrf_checks=True)
        protected.force_login(self.staff)
        self.assertEqual(protected.post(self.files, {**self.handout, "file":self.upload()}, format="multipart").status_code, 403)
        token = protected.get(reverse("session_info")).json()["csrfToken"]
        result = protected.post(self.files, {**self.handout, "file":self.upload()}, format="multipart", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(result.status_code, 201, result.data)
        detail = reverse("staff-importantfile-detail", args=[result.data["id"]])
        self.assertEqual(self.client.patch(detail, {"file":self.upload()}, format="multipart").status_code, 403)
        self.assertEqual(self.client.delete(detail).status_code, 403)
        self.client.force_login(self.student)
        for route in ["staff-session-list", "staff-importantfile-choices", "staff-session-teachers", "staff_sessions",
                      "teacher-autocomplete"]:
            self.assertEqual(self.client.get(reverse(route)).status_code, 403)

    def test_failed_database_write_discards_new_upload_and_can_be_retried(self):
        self.grant("add_importantfile")
        with patch("academics.staff_materials.StaffMaterials.audit", side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                self.client.post(self.files, {**self.handout, "file": self.upload()}, format="multipart")
        self.assertFalse(ImportantFile.objects.exists())
        self.assertEqual(self.stored_files(), [])
        result = self.client.post(self.files, {**self.handout, "file": self.upload()}, format="multipart")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(len(self.stored_files()), 1)
