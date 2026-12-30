from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from academics.models import Course
from .models import Profile, Teacher


class SessionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="fixture", password="fixture-secret")

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def test_login_rotates_csrf_and_logout_ends_session(self):
        info = self.client.get(reverse("session_info"))
        self.assertIn("no-store", info["Cache-Control"])
        self.assertFalse(info.json()["authenticated"])
        self.assertEqual(info.json()["navigation"], [])
        credentials = {"username": "fixture", "password": "fixture-secret"}
        login_url = reverse("session_login")
        self.assertEqual(self.client.post(login_url, credentials, content_type="application/json").status_code, 403)
        header = {"HTTP_X_CSRFTOKEN": info.json()["csrfToken"]}
        invalid = self.client.post(login_url, {**credentials, "password": "wrong"}, content_type="application/json", **header)
        self.assertEqual(invalid.status_code, 400)
        signed_in = self.client.post(login_url, credentials, content_type="application/json", **header)
        self.assertTrue(signed_in.json()["authenticated"])
        self.assertTrue(self.client.get(reverse("session_info")).json()["authenticated"])
        self.assertEqual(self.client.post(reverse("session_logout"), **header).status_code, 403)
        result = self.client.post(reverse("session_logout"), HTTP_X_CSRFTOKEN=signed_in.json()["csrfToken"])
        self.assertFalse(result.json()["authenticated"])
        self.assertFalse(self.client.get(reverse("session_info")).json()["authenticated"])

    def test_links_follow_student_teacher_and_staff_memberships(self):
        self.client.force_login(self.user)

        def destinations():
            return [item["href"] for item in self.client.get(reverse("session_info")).json()["navigation"]]

        self.assertEqual(destinations(), [reverse("notice")])
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.assertEqual(destinations(), [reverse("notice"), reverse("sessions"), reverse("admin:index")])
        self.assertRedirects(self.client.get(reverse("classic_home")), reverse("classic_notice"))
        self.user.is_staff = False
        self.user.save(update_fields=["is_staff"])
        Teacher.objects.create(user=self.user, name="مدرس نمونه")
        self.assertEqual(destinations(), [reverse("teacher_notice")])
        course = Course.objects.create(name="دوره نمونه", semester=1404)
        Profile.objects.create(user=self.user, course=course, national_code="0000000000")
        student_links = [reverse("notice"), reverse("student_calendar"), reverse("sessions")]
        self.assertEqual(destinations(), [reverse("teacher_notice"), *student_links])
        self.user.teacher.all().delete()
        self.assertEqual(destinations(), student_links)
