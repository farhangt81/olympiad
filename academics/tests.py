from datetime import date
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile, Teacher
from .models import Course, ImportantFile, Olympiad, Session
from .staff_materials import SessionSerializer


class MaterialsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("learner")
        self.client.force_login(self.user)
        self.subject = Olympiad.objects.create(name="ریاضی")
        self.support = Course.objects.create(name="نمونه", semester=1404)
        self.course = Course.objects.create(name="کلاس", semester=1404, support_course=self.support)
        self.teacher = Teacher.objects.create(user=User.objects.create_user("instructor"), name="مدرس")

    def file(self, course, number, subject=None):
        return ImportantFile.objects.create(course=course, olympiad=subject, number_of_file=number,
                                            title=f"Worksheet {number}", file=f"files/{number}.pdf")

    @override_settings(REACT_PORTAL_ENABLED=False)
    def test_staff_read_all_materials_without_management_permissions(self):
        staff = User.objects.create_user("staff-reader", is_staff=True)
        self.client.force_login(staff)
        other = Course.objects.create(name="Other class", semester=1405)
        self.file(self.course, 1)
        self.file(self.course, 2, self.subject)
        Session.objects.create(course=other, olympiad=self.subject, number_of_session=1,
                               title="Other lesson", teacher=self.teacher, date="2026-03-21",
                               lecture_note="files/lesson.pdf")

        def check_materials():
            groups = self.client.get(reverse("materials_api")).json()["groups"]
            self.assertEqual([(g["course"]["id"], g["olympiad"] and g["olympiad"]["id"]) for g in groups],
                             [(other.pk, self.subject.pk), (self.course.pk, None), (self.course.pk, self.subject.pk)])
            self.assertEqual(groups[0]["sessions"][0]["title"], "Other lesson")
            self.assertTrue(groups[0]["sessions"][0]["lectureNote"]["url"].endswith("/files/lesson.pdf"))
            self.assertEqual([f["title"] for g in groups for f in g["files"]], ["Worksheet 1", "Worksheet 2"])
            page = self.client.get(reverse("sessions"))
            self.assertContains(page, "Other lesson")
            self.assertContains(page, "Worksheet", count=2)
            self.assertContains(page, 'files/lesson.pdf')
            self.assertContains(page, f'href="{reverse("sessions")}"', count=1)

        check_materials()
        for route in ("staff-session-list", "staff-importantfile-list"):
            self.assertEqual(self.client.get(reverse(route)).status_code, 403)
        Teacher.objects.create(user=staff, name="Staff instructor")
        Profile.objects.create(user=staff, course=self.course, national_code="0000000000")
        check_materials()

        # Removing staff access immediately restores the ordinary enrollment boundary.
        staff.is_staff = False
        staff.save(update_fields=["is_staff"])
        group, = self.client.get(reverse("materials_api")).json()["groups"]
        self.assertEqual(group["files"][0]["title"], "Worksheet 1")
        self.assertNotContains(self.client.get(reverse("sessions")), "Other lesson")

    def test_no_enrollment_and_same_term_support_mapping(self):
        self.file(self.course, 3)
        self.file(self.support, 2, self.subject)
        self.file(self.support, 1, self.subject)
        self.file(self.support, 4, Olympiad.objects.create(name="دیگر"))
        self.file(Course.objects.create(name=self.support.name, semester=1405), 5)
        self.assertEqual(self.client.get(reverse("materials_api")).json()["groups"], [])
        self.assertNotContains(self.client.get(reverse("classic_sessions")), "Worksheet")
        Profile.objects.create(user=self.user, course=self.course, olympiad=self.subject, national_code="0000000000")
        groups = self.client.get(reverse("materials_api")).json()["groups"]
        files_by_course = {g["course"]["id"]: [f["number"] for f in g["files"]] for g in groups}
        self.assertEqual(files_by_course, {self.course.pk: [3], self.support.pk: [1, 2]})
        self.assertContains(self.client.get(reverse("classic_sessions")), "Worksheet", count=3)
        self.course.support_course.semester = 1405
        with self.assertRaises(ValidationError):
            self.course.support_course.clean()

    def test_session_order_status_and_links(self):
        Profile.objects.create(user=self.user, course=self.course, national_code="0000000000")
        for number in [2, 1]:
            Session.objects.create(course=self.course, number_of_session=number, title="نمونه", teacher=self.teacher,
                                   date="2026-03-21", lecture_note="files/lesson.pdf" if number == 1 else "",
                                   practice_not_exist=True)
        group, = self.client.get(reverse("materials_api")).json()["groups"]
        first, second = group["sessions"]
        self.assertEqual([first["number"], second["number"]], [1, 2])
        self.assertTrue(first["lectureNote"]["url"].endswith("/files/lesson.pdf"))
        self.assertEqual(first["practice"], {"url": None, "status": "unavailable"})
        self.assertEqual(second["lectureNote"], {"url": None, "status": "pending"})

    @override_settings(CHECK_LOCAL_MATERIAL_FILES=True)
    def test_missing_preview_files_are_distinct_from_pending_uploads(self):
        Profile.objects.create(user=self.user, course=self.course, national_code="0000000000")
        self.file(self.course, 1)
        session = Session.objects.create(course=self.course, number_of_session=1, title="نمونه", teacher=self.teacher,
                                         date=date(2026, 3, 21), lecture_note="files/lesson.pdf", practice="files/exists.pdf")
        with patch("academics.storage.ParspackDownloadStorage.exists", side_effect=lambda name: name == "files/exists.pdf"):
            group, = self.client.get(reverse("materials_api")).json()["groups"]
            staff = SessionSerializer(session).data
        self.assertIsNone(group["files"][0]["url"])
        self.assertEqual(group["sessions"][0]["lectureNote"], {"url": None, "status": "missing"})
        self.assertEqual(group["sessions"][0]["practice"]["status"], "available")
        self.assertEqual(staff["missing_files"], ["lecture_note"])
        self.assertTrue(staff["lecture_note"].endswith("/files/lesson.pdf"))

    def test_backfill_only_links_unique_pairs_within_semester(self):
        for semester in [1404, 1405, 1406]:
            Course.objects.create(name="کمپ طلاگیری", semester=semester)
        for semester in [1404, 1405, 1405]:
            Course.objects.create(name="رفع اشکال کمپ طلاگیری", semester=semester)
        migration = import_module("academics.migrations.0019_course_support_course")
        migration.link_existing_camps(apps, connection.schema_editor())
        rows = Course.objects.filter(name="کمپ طلاگیری").order_by("semester")
        self.assertEqual(list(rows.values_list("support_course__semester", flat=True)), [1404, None, None])
