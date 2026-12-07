from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth.models import Permission, User
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from academics.models import Course
from olympiad.test_portal_release import sample_build
from .models import Profile, Teacher


class EntryCutoverTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("mixed", password="fixture-secret", is_staff=True)
        cls.user.user_permissions.add(Permission.objects.get(codename="view_course"))
        course = Course.objects.create(name="Test course", semester=1405)
        Profile.objects.create(user=cls.user, course=course, national_code="0000000000")
        Teacher.objects.create(user=cls.user, name="Instructor")

    def setUp(self):
        static = Path(self.enterContext(TemporaryDirectory()))
        sample_build(static / "portal")
        self.enterContext(override_settings(DEBUG=False, REACT_PORTAL_ENABLED=True, STATIC_ROOT=static))
        self.client = Client(enforce_csrf_checks=True)

    def test_signin_workspace_navigation_and_signout_in_every_combination(self):
        for login, workspace in product((False, True), repeat=2):
            with self.subTest(login=login, workspace=workspace), self.settings(
                REACT_LOGIN_ENABLED=login, REACT_WORKSPACE_ENABLED=workspace
            ):
                self.assertRedirects(self.client.get(reverse("home")), reverse("login"))
                page = self.client.get(reverse("login"))
                self.assertTemplateUsed(page, "portal.html" if login else "accounts/login.html")
                self.assertIn("no-store", page["Cache-Control"])
                info = self.client.get(reverse("session_info")).json()
                creds = {"username": "mixed", "password": "fixture-secret"}
                if login:
                    resp = self.client.post(reverse("session_login"), creds, content_type="application/json",
                                            HTTP_X_CSRFTOKEN=info["csrfToken"])
                    self.assertTrue(resp.json()["authenticated"])
                else:
                    self.assertEqual(self.client.post(reverse("login"), creds).status_code, 403)
                    resp = self.client.post(reverse("login"), {**creds, "csrfmiddlewaretoken": info["csrfToken"]})
                    self.assertRedirects(resp, reverse("home"))

                self.assertRedirects(self.client.get(reverse("login")), reverse("home"))
                page = self.client.get(reverse("home"))
                self.assertTemplateUsed(page, "portal.html" if workspace else "accounts/workspace.html")
                self.assertIn("no-store", page["Cache-Control"])
                info = self.client.get(reverse("session_info")).json()
                expected = ["teacher_notice", "notice", "student_calendar", "sessions", "staff_courses", "admin:index"]
                self.assertEqual([link["href"] for link in info["navigation"]], [reverse(name) for name in expected])
                if not workspace:
                    self.assertEqual(page.context["navigation"], info["navigation"])
                    for name in expected:
                        self.assertContains(page, f'href="{reverse(name)}"')
                    self.assertNotContains(page, reverse("staff_profiles"))
                self.assertTemplateUsed(self.client.get(reverse("staff_courses")), "portal.html")

                logout = reverse("session_logout" if workspace else "logout")
                self.assertEqual(self.client.post(logout).status_code, 403)
                resp = self.client.post(logout, HTTP_X_CSRFTOKEN=info["csrfToken"])
                self.assertIn(resp.status_code, (200, 302))
                self.assertFalse(self.client.get(reverse("session_info")).json()["authenticated"])

    def test_next_validation_and_retry_across_login_switch(self):
        bookmark = reverse("staff_courses", query={"page": "2"})
        login = self.client.get(bookmark).url
        self.assertContains(self.client.get(login), 'data-portal-page="login"')
        with self.settings(REACT_LOGIN_ENABLED=False):
            page = self.client.get(login)
            self.assertEqual(page.context["next"], bookmark)
            bad = self.client.post(reverse("login"), {"username": "mixed", "password": "wrong", "next": bookmark},
                                   HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value)
            self.assertContains(bad, 'role="alert"')
            self.assertContains(bad, f'name="next" value="{bookmark}"')
        # A form opened during rollback can still POST after the switch is restored.
        response = self.client.post(reverse("login"), {"username": "mixed", "password": "fixture-secret", "next": bookmark},
                                    HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value)
        self.assertRedirects(response, bookmark)
        for enabled in (True, False):
            with self.settings(REACT_LOGIN_ENABLED=enabled):
                self.client.logout()
                unsafe = reverse("login", query={"next": "https://example.org/"})
                self.assertEqual(self.client.get(unsafe).context["next"], "")
                self.client.force_login(self.user)
                self.assertRedirects(self.client.get(unsafe), reverse("home"))

    def test_global_rollback_and_classic_entry_points(self):
        for name in ("classic_login", "login"):
            with self.settings(REACT_PORTAL_ENABLED=False, REACT_LOGIN_ENABLED=True, REACT_WORKSPACE_ENABLED=True):
                self.assertTemplateUsed(self.client.get(reverse(name)), "accounts/login.html")
        self.assertTemplateUsed(self.client.get(reverse("classic_login")), "accounts/login.html")
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("classic_home")), reverse("classic_teacher_notice"))
        with self.settings(REACT_PORTAL_ENABLED=False, REACT_WORKSPACE_ENABLED=True):
            self.assertRedirects(self.client.get(reverse("home")), reverse("teacher_notice"))
