import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from academics.models import Course
from accounts.models import Profile, Teacher
from notices.models import CourseNotice
from .portal_assets import check_collected_portal, portal_entry


def sample_build(directory):
    assets = directory / "assets"
    assets.mkdir(parents=True)
    (assets / "sample.js").write_text("export {};")
    (assets / "sample.css").write_text("body {}")
    (assets / "sample.woff").write_bytes(b"fixture")
    (directory / "manifest.json").write_text(json.dumps({
        "src/main.tsx": {"file": "assets/sample.js", "css": ["assets/sample.css"], "assets": ["assets/sample.woff"]}
    }))


class PortalReleaseTests(SimpleTestCase):
    def test_collected_portal_works_without_the_build_directory(self):
        with TemporaryDirectory() as tmp:
            build, static = Path(tmp) / "build", Path(tmp) / "static"
            sample_build(build)
            with override_settings(DEBUG=False, REACT_PORTAL_ENABLED=True, FRONTEND_BUILD=build, STATIC_ROOT=static,
                                   STATICFILES_DIRS=[("portal", build)], STATIC_URL="/release-static/"):
                self.assertEqual(check_collected_portal(None)[0].id, "olympiad.E001")
                call_command("collectstatic", interactive=False, verbosity=0)
                build.rename(Path(tmp) / "archived-build")
                self.assertEqual(check_collected_portal(None), [])
                login = self.client.get(reverse("login"))
                self.assertContains(login, '/release-static/portal/assets/sample.js')
                self.assertContains(login, '/release-static/portal/assets/sample.css')
                (static / "portal/assets/sample.woff").unlink()
                self.assertEqual(check_collected_portal(None)[0].id, "olympiad.E002")

    def test_development_prefers_the_watched_build(self):
        with TemporaryDirectory() as tmp:
            build, static = Path(tmp) / "build", Path(tmp) / "static"
            sample_build(build)
            sample_build(static / "portal")
            manifest = build / "manifest.json"
            manifest.write_text(manifest.read_text().replace("sample.js", "rebuilt.js"))
            with override_settings(DEBUG=True, FRONTEND_BUILD=build, STATIC_ROOT=static):
                self.assertEqual(portal_entry()["script"], "portal/assets/rebuilt.js")


class CalendarCutoverTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user("reader")
        course = Course.objects.create(name="Spring", semester=1405)
        teacher = Teacher.objects.create(name="Instructor", user=User.objects.create_user("instructor"))
        Profile.objects.create(user=cls.student, national_code="0000000001", course=course)
        cls.lesson = CourseNotice.objects.create(course=course, teacher=teacher, start_date="2026-03-21",
                                                 starts_at="10:00", ends_at="11:00", topic="Release check")

    def test_deep_links_keep_the_same_period_across_workflow_rollback(self):
        with TemporaryDirectory() as tmp:
            static = Path(tmp)
            sample_build(static / "portal")
            with override_settings(DEBUG=False, STATIC_ROOT=static, REACT_PORTAL_ENABLED=True):
                url = reverse("student_calendar")
                bookmark = url + "?view=week&date=2026-03-23"
                redirect = self.client.get(bookmark)
                self.assertEqual(parse_qs(urlsplit(redirect.url).query)["next"], [bookmark])
                self.assertContains(self.client.get(redirect.url), 'data-next="/notice/calendar/?view=week&amp;date=2026-03-23"')
                self.client.force_login(self.student)
                for params in ({"view": "day", "date": "2026-03-21"}, {"view": "week", "week": "2026-03-23"},
                               {"view": "week", "date": "2026-03-23"}, {"view": "month", "date": "2026-03-23"},
                               {"view": "month", "jy": "1405", "jm": "1"}):
                    with self.subTest(params=params):
                        react = self.client.get(url, params)
                        self.assertContains(react, 'id="calendar-window"')
                        period = react.context["calendar_window"]
                        self.assertIn("2026-03-21", period["days"])
                        with override_settings(REACT_STUDENT_CALENDAR_ENABLED=False):
                            classic = self.client.get(url, params)
                            self.assertTemplateUsed(classic, "notices/student_calendar.html")
                            if params["view"] == "month":
                                days = [day for week in classic.context["weeks"] for day in week]
                                self.assertEqual([day["date"].isoformat() for day in days], period["days"])
                                self.assertContains(classic, "Spring")
                            else:
                                self.assertContains(classic, "Release check")
                                self.assertEqual([day["date"].isoformat() for day in classic.context["week"]], period["days"])
                            self.assertTemplateUsed(self.client.get(reverse("home")), "portal.html")
                            events = self.client.get(reverse("calendar_api"), {"from": period["start"], "to": period["end"]})
                            self.assertEqual([e["seriesId"] for e in events.json()["events"]], [self.lesson.pk])
                with override_settings(REACT_PORTAL_ENABLED=False, REACT_STUDENT_CALENDAR_ENABLED=True):
                    self.assertTemplateUsed(self.client.get(bookmark), "notices/student_calendar.html")
