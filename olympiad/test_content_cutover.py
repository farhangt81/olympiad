from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import Course, ImportantFile
from accounts.models import Profile, Teacher
from notices.models import Notice, TeacherNotice
from .test_portal_release import sample_build


class ContentCutoverTests(TestCase):
    workflows = (
        ("notice", "classic_notice", "REACT_STUDENT_NOTICES_ENABLED", "notices"),
        ("teacher_notice", "classic_teacher_notice", "REACT_TEACHER_NOTICES_ENABLED", "teacher-notices"),
        ("sessions", "classic_sessions", "REACT_COURSE_MATERIALS_ENABLED", "materials"),
    )

    @classmethod
    def setUpTestData(cls):
        cls.reader = User.objects.create_user("dual-role")
        cls.student = User.objects.create_user("student-only")
        cls.teacher = User.objects.create_user("teacher-only")
        for user in (cls.reader, cls.teacher):
            Teacher.objects.create(user=user, name="Instructor")
        support = Course.objects.create(name="Support", semester=1405)
        course = Course.objects.create(name="Regular", semester=1405, support_course=support)
        for user in (cls.reader, cls.student):
            Profile.objects.create(user=user, course=course, national_code="0000000001")
        ImportantFile.objects.create(course=support, number_of_file=1, title="Support worksheet", file="files/demo.pdf")
        ImportantFile.objects.create(course=course, number_of_file=1, title="Pending file", file="")
        other = Course.objects.create(name="Other", semester=1405)
        ImportantFile.objects.create(course=other, number_of_file=1, title="Other worksheet", file="files/private.pdf")
        for model in (Notice, TeacherNotice):
            model.objects.bulk_create([model(text=f"{model.__name__} row {i}", show_to_all=True) for i in range(21)])

    def setUp(self):
        static = Path(self.enterContext(TemporaryDirectory()))
        sample_build(static / "portal")
        self.enterContext(override_settings(DEBUG=False, STATIC_ROOT=static, REACT_PORTAL_ENABLED=True))
        self.client.force_login(self.reader)

    def test_mixed_switches_keep_bookmarks_and_classic_aliases(self):
        for enabled in product((False, True), repeat=3):
            switches = {workflow[2]: value for workflow, value in zip(self.workflows, enabled)}
            with self.subTest(switches=switches), self.settings(**switches):
                for (route, alias, switch, screen) in self.workflows:
                    params = {"page": 2} if route != "sessions" else {}
                    page = self.client.get(reverse(route), params)
                    self.assertEqual(page.status_code, 200)
                    self.assertIn("no-store", page.headers["Cache-Control"])
                    if switches[switch]:
                        self.assertContains(page, f'data-screen="{screen}"')
                        self.assertEqual(page.context["classic_url"], reverse(alias, query=params))
                    else:
                        self.assertNotContains(page, 'id="root"')
                    classic = self.client.get(reverse(alias), params)
                    self.assertNotContains(classic, 'id="root"')
                    for response in ([classic] if switches[switch] else [classic, page]):
                        if route == "sessions":
                            self.assertContains(response, "Support worksheet")
                            self.assertContains(response, "Pending file")
                            self.assertNotContains(response, "Other worksheet")
                        else:
                            model = Notice if route == "notice" else TeacherNotice
                            self.assertEqual([n.text for n in response.context["notices"]], [f"{model.__name__} row 0"])
                            self.assertContains(response, 'href="?page=1"')
                self.assertTemplateUsed(self.client.get(reverse("home")), "portal.html")

    def test_global_rollback_and_api_parity(self):
        flags = {workflow[2]: True for workflow in self.workflows}
        with self.settings(REACT_PORTAL_ENABLED=False, **flags):
            for route, api in (("notice", "notice_api"), ("teacher_notice", "teacher_notice_api")):
                args = {"page": 2}
                classic = self.client.get(reverse(route), args)
                rows = self.client.get(reverse(api), args).json()["results"]
                self.assertEqual([n.pk for n in classic.context["notices"]], [n["id"] for n in rows])
            classic = self.client.get(reverse("sessions"))
            groups = self.client.get(reverse("materials_api")).json()["groups"]
            self.assertEqual([g["course"].pk for g in classic.context["course_files"]], [g["course"]["id"] for g in groups])

    def test_authentication_and_feed_role_checks_survive_rollback(self):
        for enabled in (False, True):
            with self.settings(**{w[2]: enabled for w in self.workflows}):
                self.client.logout()
                for route, *_ in self.workflows:
                    bookmark = reverse(route, query={"page": 2})
                    response = self.client.get(bookmark)
                    self.assertEqual(response.status_code, 302)
                    self.assertEqual(parse_qs(urlsplit(response.url).query)["next"], [bookmark])
                self.client.force_login(self.student)
                self.assertEqual(self.client.get(reverse("teacher_notice")).status_code, 403)
                self.client.force_login(self.teacher)
                self.assertEqual(self.client.get(reverse("notice")).status_code, 403)
