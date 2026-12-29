import hashlib
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from academics.models import Course
from accounts.models import Profile
from .base import EducationThrottle


TOKEN = "synthetic-education-test-credential"
TOKEN_DIGEST = hashlib.sha256(TOKEN.encode()).hexdigest()


class EducationTestClient(Client):
    def get(self, path, data=None, secure=True, **extra):
        return super().get(path, data, secure=secure, **extra)


@override_settings(EDUCATION_API_TOKEN_SHA256=TOKEN_DIGEST, EDUCATION_API_ID_KEY="12" * 32)
class IntegrationTestCase(TestCase):
    client_class = EducationTestClient

    def setUp(self):
        super().setUp()
        cache.delete("education:v1:requests")
        self.addCleanup(cache.delete, "education:v1:requests")
        self.client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {TOKEN}"


class IntegrationAccessTests(IntegrationTestCase):
    routes = ("courses", "olympiads", "teachers", "students", "enrollments",
              "calendar", "sessions", "materials", "important-files")
    endpoint = "/api/integrations/v1/courses/"

    def test_denies_unconfigured_requests_and_http(self):
        for config in ({"EDUCATION_API_TOKEN_SHA256": ""}, {"EDUCATION_API_ID_KEY": ""},
                       {"EDUCATION_API_ID_KEY": "invalid"}, {"EDUCATION_API_ID_KEY": TOKEN_DIGEST}):
            with self.settings(**config), self.assertNumQueries(0):
                self.assertEqual(self.client.get(self.endpoint).status_code, 404)
        self.assertEqual(self.client.get(self.endpoint, secure=False).status_code, 403)

    def test_invalid_credentials_do_not_query_data_or_echo_tokens(self):
        for auth in ("", "Basic " + TOKEN, "Bearer", "Bearer " + TOKEN + "x", f"Bearer {TOKEN} extra"):
            with self.assertNumQueries(0):
                response = self.client.get(self.endpoint, HTTP_AUTHORIZATION=auth)
                self.assertEqual(response.status_code, 401)
                self.assertIn("Bearer", response["WWW-Authenticate"])
                self.assertNotIn(TOKEN.encode(), response.content)
                self.assertIn("no-store", response["Cache-Control"])

    def test_no_session_bypass_and_no_bearer_access_to_staff_endpoints(self):
        staff = User.objects.create_user("operator", is_staff=True, is_superuser=True)
        browser = Client()
        browser.force_login(staff)
        for name in self.routes:
            path = reverse(f"education:{name}")
            self.assertEqual(path, f"/api/integrations/v1/{name}/")
            self.assertEqual(browser.get(path, secure=True).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/staff/profiles/").status_code, 403)

    def test_get_only_json_and_no_session_cookie(self):
        for name in self.routes:
            path = reverse(f"education:{name}")
            dates = {"from": "2027-01-02", "to": "2027-01-09"} if name == "calendar" else {}
            response = self.client.get(path, dates)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/json")
            self.assertEqual(response["Allow"], "GET")
            self.assertIn("no-store", response["Cache-Control"])
            self.assertFalse(response.cookies)
            self.assertEqual(response.json(), {"count": 0, "next": None, "previous": None, "results": []})
            for method in ("POST", "PUT", "PATCH", "DELETE"):
                with self.subTest(endpoint=name, method=method), self.assertNumQueries(0):
                    self.assertEqual(self.client.generic(method, path, secure=True).status_code, 405)

    def test_token_rotation_does_not_change_student_id(self):
        user = User.objects.create_user("private-username")
        course = Course.objects.create(name="Test", semester=1405)
        Profile.objects.create(user=user, course=course, national_code="0000000001")
        path = reverse("education:students")
        original = self.client.get(path).json()["results"][0]["id"]
        replacement = "replacement-synthetic-token-for-tests"
        with self.settings(EDUCATION_API_TOKEN_SHA256=hashlib.sha256(replacement.encode()).hexdigest()):
            self.assertEqual(self.client.get(path).status_code, 401)
            response = self.client.get(path, HTTP_AUTHORIZATION=f"Bearer {replacement}")
            self.assertEqual(response.json()["results"][0]["id"], original)
        with self.settings(EDUCATION_API_ID_KEY="23" * 32):
            self.assertNotEqual(self.client.get(path).json()["results"][0]["id"], original)

    def test_unknown_repeated_and_out_of_range_filters_fail(self):
        for query in ("page_size=0", "page_size=201", "page_size=-1", "page=last", "page=2&page=1",
                      "updated_since=2027-01-01", "access_token=secret"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(self.endpoint + "?" + query).status_code, 400)
        self.assertEqual(self.client.get(self.endpoint, {"page": 2}).status_code, 404)

    @patch.object(EducationThrottle, "rate", "2/min")
    def test_limit_is_shared_across_routes_and_only_counts_authenticated_calls(self):
        self.assertEqual(self.client.get(self.endpoint, HTTP_AUTHORIZATION="").status_code, 401)
        self.assertEqual(self.client.get(self.endpoint).status_code, 200)
        self.assertEqual(self.client.get(reverse("education:students")).status_code, 200)
        response = self.client.get(reverse("education:teachers"))
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response["Retry-After"]), 0)
