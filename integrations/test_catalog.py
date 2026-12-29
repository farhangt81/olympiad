from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.urls import reverse

from academics.models import Course, ImportantFile, Olympiad, Session
from academics.storage import ParspackDownloadStorage
from accounts.models import Teacher
from .test_base import IntegrationTestCase


class CatalogTests(IntegrationTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.support = Course.objects.create(name="Support", semester=1405)
        cls.course = Course.objects.create(name="Course", semester=1405, support_course=cls.support)
        cls.subject = Olympiad.objects.create(name="Physics")
        user = User.objects.create_user("09121111111")
        cls.teacher = Teacher.objects.create(name="Teacher", user=user, olympiad=cls.subject)
        cls.lesson = Session.objects.create(
            course=cls.course, olympiad=cls.subject, number_of_session=3, title="Lesson",
            teacher=cls.teacher, section="Chapter", topic="Waves", date="2027-01-02",
            lecture_note="files/private.pdf", practice_not_exist=True, video_status="uploaded",
        )
        cls.general = Session.objects.create(
            course=cls.course, teacher=cls.teacher, number_of_session=1, title="General",
            date="2027-01-03", section="Introduction", topic="Light",
        )
        cls.file = ImportantFile.objects.create(
            course=cls.course, olympiad=cls.subject, title="Worksheet", number_of_file=2, file="files/private.pdf",
        )

    def page(self, route, **params):
        response = self.client.get(reverse("education:" + route), params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_catalog_pagination_and_course_support_link(self):
        first = self.page("courses", page_size=1)
        self.assertEqual(first["results"], [
            {"id": self.support.pk, "name": "Support", "semester": 1405, "support_course_id": None},
        ])
        self.assertEqual(first["count"], 2)
        url = urlsplit(first["next"])
        self.assertEqual(url.scheme, "https")
        self.assertEqual(parse_qs(url.query), {"page_size": ["1"], "page": ["2"]})
        second = self.client.get(first["next"]).json()
        self.assertIsNone(second["next"])
        self.assertEqual(second["results"][0]["support_course_id"], self.support.pk)
        self.assertEqual(self.page("olympiads")["results"], [{"id": self.subject.pk, "name": "Physics"}])

    def test_sessions_join_to_teacher_directory_without_contact_fields(self):
        teacher, = self.page("teachers")["results"]
        with self.assertNumQueries(2):
            lesson, general = self.page("sessions")["results"]
        self.assertEqual(datetime.fromisoformat(lesson.pop("updated_at")), self.lesson.updated_at)
        self.assertEqual(lesson, {
            "id": self.lesson.pk, "course_id": self.course.pk, "olympiad_id": self.subject.pk,
            "teacher_id": teacher["id"], "number": 3, "title": "Lesson", "section": "Chapter",
            "topic": "Waves", "date": "2027-01-02",
        })
        self.assertIsNone(general["olympiad_id"])

    @patch.object(ParspackDownloadStorage, "url", side_effect=AssertionError)
    @patch.object(ParspackDownloadStorage, "_connect", side_effect=AssertionError)
    def test_metadata_has_no_download_urls_or_remote_storage_calls(self, connect, url):
        attached, pending = self.page("materials")["results"]
        self.assertEqual(datetime.fromisoformat(attached.pop("updated_at")), self.lesson.updated_at)
        self.assertEqual(attached, {
            "session_id": self.lesson.pk, "course_id": self.course.pk, "olympiad_id": self.subject.pk,
            "video_status": "uploaded", "lecture_note_status": "attached", "practice_status": "unavailable",
        })
        self.assertEqual(pending["video_status"], "editing")
        self.assertEqual(pending["practice_status"], "pending")
        self.assertEqual(pending["lecture_note_status"], "pending")
        item, = self.page("important-files")["results"]
        self.assertEqual(datetime.fromisoformat(item.pop("updated_at")), self.file.updated_at)
        self.assertEqual(item, {
            "id": self.file.pk, "course_id": self.course.pk, "olympiad_id": self.subject.pk,
            "number": 2, "title": "Worksheet", "has_file": True,
        })

    def test_subject_course_and_exclusive_date_bounds(self):
        for endpoint in ("sessions", "materials"):
            self.assertEqual(self.page(endpoint, olympiad_id="none")["count"], 1)
            self.assertEqual(self.page(endpoint, **{"from": "2027-01-03"})["count"], 1)
            scoped = self.page(endpoint, **{"from": "2027-01-02", "to": "2027-01-03"})
            self.assertEqual(scoped["count"], 1)
            self.assertEqual(scoped["results"][0]["olympiad_id"], self.subject.pk)
        for endpoint in ("sessions", "materials", "important-files"):
            self.assertEqual(self.page(endpoint, course_id=self.support.pk)["count"], 0)
            self.assertEqual(self.page(endpoint, course_id=self.course.pk, olympiad_id=self.subject.pk)["count"], 1)

    def test_updated_since_is_inclusive_and_accepts_explicit_offsets(self):
        when = datetime(2027, 1, 1, 10, 0, 0, 123456, tzinfo=timezone.utc)
        Session.objects.update(updated_at=when)
        ImportantFile.objects.update(updated_at=when)
        for endpoint in ("sessions", "materials", "important-files"):
            self.assertGreater(self.page(endpoint, updated_since="2027-01-01T13:30:00.123456+03:30")["count"], 0)
            self.assertEqual(self.page(endpoint, updated_since="2027-01-01T10:00:00.123457Z")["count"], 0)

    def test_bad_filter_cannot_silently_return_the_full_catalog(self):
        for params in ({"from": "2027-02-29"}, {"to": "20270103"}, {"from": "2027-01-02", "to": "2027-01-02"},
                       {"updated_since": "2027-01-01"}, {"updated_since": "2027-01-01T10:00:00"},
                       {"course_id": 0}, {"course_id": "9" * 30}, {"olympiad_id": "null"}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(reverse("education:sessions"), params).status_code, 400)
