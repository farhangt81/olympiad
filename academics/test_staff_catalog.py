from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from .models import Course, Olympiad


class StaffCatalogTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("catalog-editor", is_staff=True)
        self.course = Course.objects.create(name="کمپ", semester=1404)
        self.client.force_login(self.staff)
        self.courses = reverse("staff-course-list")
        self.detail = reverse("staff-course-detail", args=[self.course.pk])

    def grant(self, *permissions):
        self.staff.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="academics", codename__in=permissions
        ))

    def test_staff_status_and_permissions_on_both_models(self):
        self.grant("view_course")
        self.assertEqual(self.client.get(self.courses).status_code, 200)
        self.assertEqual(self.client.get(self.detail).status_code, 200)
        self.assertEqual(self.client.post(self.courses, {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.patch(self.detail, {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.delete(self.detail).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff-olympiad-list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff_olympiads")).status_code, 403)
        with override_settings(REACT_PORTAL_ENABLED=True):
            links = self.client.get(reverse("session_info")).json()["navigation"]
            self.assertIn(reverse("staff_courses"), [item["href"] for item in links])
            self.assertNotIn(reverse("staff_olympiads"), [item["href"] for item in links])
        with override_settings(REACT_PORTAL_ENABLED=False):
            self.assertRedirects(self.client.get(reverse("staff_courses")), reverse("admin:academics_course_changelist"))
        self.staff.is_staff = False
        self.staff.save(update_fields=["is_staff"])
        self.assertEqual(self.client.get(self.courses).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.courses).status_code, 403)

    def test_add_only_and_csrf(self):
        self.grant("add_olympiad")
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        url = reverse("staff-olympiad-list")
        self.assertEqual(client.get(url).status_code, 403)
        data = {"name": "ریاضی"}
        self.assertEqual(client.post(url, data, content_type="application/json").status_code, 403)
        token = client.get(reverse("session_info")).json()["csrfToken"]
        response = client.post(url, data, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Olympiad.objects.filter(name="ریاضی").exists())

    def test_course_crud_validation_and_audit(self):
        self.grant("add_course", "change_course", "delete_course")
        data = {"name": "کلاس جدید", "semester": 1404, "support_course": self.course.pk}
        response = self.client.post(self.courses, data, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        detail = reverse("staff-course-detail", args=[response.json()["id"]])
        self.assertEqual(self.client.get(detail).json()["support_name"], self.course.name)
        self.assertEqual(self.client.delete(self.detail).status_code, 409)
        for changes, field in [({"support_course": response.json()["id"]}, "support_course"),
                               ({"semester": 1405}, "support_course"), ({"id": 99}, "id")]:
            result = self.client.patch(detail, changes, content_type="application/json")
            self.assertEqual(result.status_code, 400)
            self.assertIn(field, result.json())
        self.assertEqual(self.client.patch(self.detail, {"semester": 1405}, content_type="application/json").status_code, 400)
        changed = self.client.patch(detail, {"name": "نام دیگر"}, content_type="application/json")
        self.assertEqual(changed.json()["name"], "نام دیگر")
        self.assertEqual(self.client.delete(detail).status_code, 204)
        Profile.objects.create(user=self.staff, course=self.course, national_code="0000000000")
        self.assertEqual(self.client.delete(self.detail).status_code, 409)
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("user_id", "action_flag")),
                         [(self.staff.pk, flag) for flag in (ADDITION, CHANGE, DELETION)])

    def test_filtered_paginated_listing(self):
        self.grant("view_course")
        Course.objects.bulk_create([Course(name="match", semester=1404) for _ in range(26)])
        Course.objects.create(name="match", semester=1405)
        params = {"search": "match", "semester": 1404}
        first = self.client.get(self.courses, params)
        self.assertIn("no-store", first["Cache-Control"])
        self.assertEqual(first.json()["count"], 26)
        second = self.client.get(self.courses, {**params, "page": 2}).json()
        ids = [row["id"] for row in first.json()["results"] + second["results"]]
        self.assertEqual(len(set(ids)), 26)
        self.assertEqual(ids, sorted(ids))
        self.assertIn("semester", self.client.get(self.courses, {"semester": "invalid"}).json())
