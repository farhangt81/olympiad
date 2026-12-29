from django.contrib.auth.models import User

from academics.models import Course, Olympiad
from accounts.models import Teacher
from notices.models import CourseNotice, CourseNoticeException, CourseNoticeMove, CourseNoticeOverride

from .identity import teacher_id
from .test_base import IntegrationTestCase


class CalendarTests(IntegrationTestCase):
    url = "/api/integrations/v1/calendar/"

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.course = Course.objects.create(name="دوره", semester=1405)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        # A teacher's membership ID and login ID can differ.
        User.objects.create_user("other-account")
        cls.teacher = Teacher.objects.create(name="مدرس", user=User.objects.create_user("teacher"))
        cls.substitute = Teacher.objects.create(name="جانشین", user=User.objects.create_user("substitute"))

    def series(self, **fields):
        defaults = dict(course=self.course, olympiad=self.subject, teacher=self.teacher, topic="هندسه",
                        starts_at="10:00", ends_at="12:00", start_date="2026-03-21",
                        course_link="https://example.org/private")
        return CourseNotice.objects.create(**(defaults | fields))

    def events(self, start="2026-03-21", end="2026-03-22", **filters):
        response = self.client.get(self.url, {"from": start, "to": end, **filters})
        self.assertEqual(response.status_code, 200)
        return response.json()["results"]

    def test_move_between_windows_preserves_identity_and_uses_effective_values(self):
        series = self.series()
        original, = self.events()
        move = CourseNoticeMove.objects.create(
            series=series, original_date="2026-03-21", new_date="2026-04-04",
            teacher=self.substitute, topic="جبر", starts_at="11:15", number_of_period=2,
            course_link="https://example.org/other-private",
        )
        self.assertEqual(self.events(), [])
        moved, = self.events("2026-04-04", "2026-04-05")
        self.assertEqual(moved, {
            "id": f"{series.pk}:2026-03-21", "series_id": series.pk,
            "original_date": "2026-03-21", "date": "2026-04-04", "schedule_status": "moved",
            "starts_at": "2026-04-04T11:15:00+03:30", "ends_at": "2026-04-04T12:00:00+03:30",
            "course_id": self.course.pk, "olympiad_id": self.subject.pk,
            "teacher_id": teacher_id(self.substitute.user_id), "topic": "جبر", "periods": 2,
        })
        self.assertEqual(original["id"], moved["id"])
        move.delete()
        self.assertEqual(self.events(), [original])
        self.assertEqual(self.events("2026-04-04", "2026-04-05"), [])

    def test_recurring_cancellation_override_and_exclusive_end(self):
        weekly = self.series(repeat_weekly=True)
        CourseNoticeException.objects.create(series=weekly, date="2026-03-28")
        CourseNoticeOverride.objects.create(series=weekly, date="2026-04-04", teacher=self.substitute,
                                            topic="آمار", starts_at="09:00")
        rows = self.events(end="2026-04-11")
        self.assertEqual([(r["date"], r["schedule_status"]) for r in rows], [
            ("2026-03-21", "scheduled"), ("2026-03-28", "cancelled"), ("2026-04-04", "scheduled"),
        ])
        self.assertEqual(len({r["id"] for r in rows}), 3)
        self.assertEqual(rows[0]["teacher_id"], teacher_id(self.teacher.user_id))
        self.assertEqual(rows[2]["teacher_id"], teacher_id(self.substitute.user_id))
        self.assertEqual(rows[2]["starts_at"], "2026-04-04T09:00:00+03:30")
        self.assertEqual(rows[2]["topic"], "آمار")

    def test_catalog_filters_and_nullable_scope(self):
        self.series()
        self.series(course=None, olympiad=None, starts_at="09:00")
        self.series(olympiad=None, starts_at="11:00")
        rows = self.events()
        self.assertEqual([(r["course_id"], r["olympiad_id"]) for r in rows], [
            (None, None), (self.course.pk, self.subject.pk), (self.course.pk, None),
        ])
        self.assertEqual(self.events(course_id=self.course.pk), rows[1:])
        self.assertEqual(self.events(olympiad_id=self.subject.pk), rows[1:2])

    def test_requires_iso_dates_and_at_most_42_days(self):
        self.assertEqual(self.events(end="2026-05-02"), [])
        self.assertEqual(self.events("9999-12-30", "9999-12-31"), [])
        for params in ({}, {"from": "2026-03-21"}, {"from": "20260321", "to": "2026-03-22"},
                       {"from": "2026-03-21", "to": "2026-03-21"}, {"from": "2026-03-21", "to": "2026-05-03"}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(self.url, params).status_code, 400)
