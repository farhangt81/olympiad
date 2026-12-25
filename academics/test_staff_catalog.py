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
        data = {"name": "کلاس جدید", "semester": 1404}
        response = self.client.post(self.courses, data, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        detail = reverse("staff-course-detail", args=[response.json()["id"]])
        self.assertIsNone(Course.objects.get(pk=response.json()["id"]).support_course_id)
        for changes, field in [({"semester": "invalid"}, "semester"), ({"id": 99}, "id")]:
            result = self.client.patch(detail, changes, content_type="application/json")
            self.assertEqual(result.status_code, 400)
            self.assertIn(field, result.json())
        changed = self.client.patch(detail, {"name": "نام دیگر", "semester": 1405}, content_type="application/json")
        self.assertEqual(changed.json()["name"], "نام دیگر")
        self.assertEqual(changed.json()["semester"], 1405)
        self.assertEqual(self.client.delete(detail).status_code, 204)
        Profile.objects.create(user=self.staff, course=self.course, national_code="0000000000")
        self.assertEqual(self.client.delete(self.detail).status_code, 409)
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("user_id", "action_flag")),
                         [(self.staff.pk, flag) for flag in (ADDITION, CHANGE, DELETION)])

    def test_staff_api_preserves_hidden_course_link(self):
        self.grant("add_course", "change_course", "delete_course")
        camp = Course.objects.create(name="دوره", semester=1404, support_course=self.course)
        url = reverse("staff-course-detail", args=[camp.pk])
        fields = {"id", "name", "semester"}
        self.assertEqual(set(self.client.get(url).json()), fields)
        for row in self.client.get(self.courses).json()["results"]:
            self.assertEqual(set(row), fields)
        payload = {"name": "نام تازه", "semester": "۱۴۰۴"}
        result = self.client.put(url, payload, content_type="application/json")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(set(result.json()), fields)
        self.assertEqual(self.client.post(self.courses, {**payload, "support_course": self.course.pk},
                                         content_type="application/json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"support_course": None}, content_type="application/json").status_code, 400)
        for endpoint in (url, self.detail):
            invalid = self.client.patch(endpoint, {"semester": 1405}, content_type="application/json")
            self.assertEqual(invalid.status_code, 400)
            self.assertEqual(set(invalid.json()), {"semester"})
        self.assertEqual(self.client.delete(self.detail).status_code, 409)
        camp.refresh_from_db()
        self.assertEqual((camp.name, camp.semester, camp.support_course_id), ("نام تازه", 1404, self.course.pk))

    def test_admin_forms_do_not_show_or_change_course_link(self):
        self.grant("add_course", "change_course")
        camp = Course.objects.create(name="دوره", semester=1404, support_course=self.course)
        add = reverse("admin:academics_course_add")
        edit = reverse("admin:academics_course_change", args=[camp.pk])
        for url in (add, edit):
            response = self.client.get(url)
            self.assertNotContains(response, "support_course")
            self.assertNotContains(response, "کلاس رفع اشکال")
        self.assertEqual(self.client.post(add, {"name": "تازه", "semester": 1404,
                                                "support_course": self.course.pk}).status_code, 302)
        self.assertIsNone(Course.objects.get(name="تازه").support_course_id)
        self.assertEqual(self.client.post(edit, {"name": "جدید", "semester": 1404, "support_course": ""}).status_code, 302)
        invalid = self.client.post(edit, {"name": "جدید", "semester": 1405})
        self.assertEqual(invalid.status_code, 200)
        self.assertIn("semester", invalid.context["adminform"].form.errors)
        self.assertNotContains(invalid, "support_course")
        camp.refresh_from_db()
        self.assertEqual((camp.name, camp.semester, camp.support_course_id), ("جدید", 1404, self.course.pk))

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
