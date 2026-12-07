from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from academics.models import Course, Olympiad
from accounts.models import Profile, Teacher
from .calendar_window import calendar_window
from .models import CourseNotice, CourseNoticeColor, CourseNoticeException, CourseNoticeMove, CourseNoticeOverride


class StudentCalendarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("calendar-student")
        cls.course = Course.objects.create(name="دوره", semester=1405)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        cls.teacher = Teacher.objects.create(name="مدرس", user=User.objects.create_user("calendar-teacher"))
        Profile.objects.create(user=cls.user, course=cls.course, olympiad=cls.subject, national_code="0000000000")

    def setUp(self):
        self.client.force_login(self.user)

    def series(self, **fields):
        defaults = dict(course=self.course, olympiad=self.subject, teacher=self.teacher,
                        topic="Seminar", starts_at="10:00", ends_at="12:00", start_date="2026-03-21")
        return CourseNotice.objects.create(**(defaults | fields))

    def events(self, start="2026-03-21", end="2026-03-28"):
        response = self.client.get(reverse("calendar_api"), {"from": start, "to": end})
        self.assertEqual(response.status_code, 200)
        return response.json()["events"]

    def test_exact_enrollment_pairs_and_general_classes(self):
        other = Course.objects.create(name="Other", semester=1405)
        Profile.objects.create(user=self.user, course=other, national_code="0000000000")
        first = self.series()
        second = self.series(course=other, olympiad=None)
        self.series(olympiad=None)
        self.series(course=other)
        self.assertEqual({row["seriesId"] for row in self.events()}, {first.pk, second.pk})
        self.user.profile.all().delete()
        self.assertEqual(self.events(), [])

    def test_inclusive_repeat_end_overrides_cancellations_and_overlaps(self):
        weekly = self.series(repeat_weekly=True, repeat_until="2026-04-04")
        other = self.series(starts_at="10:30")
        CourseNoticeException.objects.create(series=weekly, date="2026-03-28")
        CourseNoticeOverride.objects.create(series=weekly, date="2026-04-04", topic="Revision", starts_at="09:00")
        CourseNoticeColor.objects.create(course=self.course, bg_color="#112233")
        rows = self.events("2026-03-21", "2026-04-12")
        self.assertEqual([(r["date"], r["seriesId"]) for r in rows], [
            ("2026-03-21", weekly.pk), ("2026-03-21", other.pk), ("2026-04-04", weekly.pk)])
        self.assertEqual((rows[-1]["topic"], rows[-1]["start"], rows[-1]["color"]),
                         ("Revision", "09:00:00", "#112233"))
        self.assertEqual(self.events("2026-03-22", "2026-04-04"), [])

    def test_moves_across_range_share_identity_with_classic_and_staff_calendar(self):
        source = self.series(start_date="2026-02-01")
        CourseNoticeMove.objects.create(series=source, original_date="2026-02-01", new_date="2026-03-21",
                                        topic="Moved seminar", starts_at="11:00")
        departed = self.series()
        CourseNoticeMove.objects.create(series=departed, original_date="2026-03-21", new_date="2026-04-25")
        row, = self.events()
        self.assertEqual((row["seriesId"], row["originalDate"], row["date"], row["moved"]),
                         (source.pk, "2026-02-01", "2026-03-21", True))
        classic = self.client.get(reverse("classic_calendar"), {"date": "2026-03-21"})
        self.assertContains(classic, "Moved seminar")
        self.assertEqual(classic.context["week"][0]["events"][0]["obj"].series_id, source.pk)
        self.client.force_login(User.objects.create_superuser("scheduler"))
        staff = self.client.get(reverse("admin:course_notice_calendar"), {"view": "day", "date": "2026-03-21"})
        self.assertContains(staff, "Moved seminar")
        self.assertEqual(self.events("2026-02-01", "2026-02-02"), [])

    def test_bounds_and_authentication(self):
        for params in [{}, {"from": "invalid", "to": "2026-01-03"},
                       {"from": "2026-01-01", "to": "2026-01-01"}, {"from": "2026-01-01", "to": "2026-03-01"}]:
            self.assertEqual(self.client.get(reverse("calendar_api"), params).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("calendar_api")).status_code, 403)

    def test_jalali_new_year_and_saturday_first_bookmarks(self):
        today = date(2026, 3, 21)
        month = calendar_window({"view": "month", "jy": "1405", "jm": "1"}, today)
        self.assertEqual(month["anchor"], "2026-03-21")
        self.assertIn("date=2026-03-20", month["previous"])
        self.assertIn("date=2026-04-21", month["next"])
        self.assertEqual(len(month["days"]), 35)
        week = calendar_window({"view": "week", "week": "2026-03-23"}, today)
        self.assertEqual((week["start"], week["end"]), ("2026-03-21", "2026-03-28"))
