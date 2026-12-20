from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase
from django.urls import reverse


class ReadinessTests(TestCase):
    def test_ready_after_migrations(self):
        response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertFalse(response.cookies)

    def test_database_failure_returns_generic_unavailable(self):
        with patch("olympiad.health.connection.cursor", side_effect=OperationalError("private details")):
            response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b"unavailable")
