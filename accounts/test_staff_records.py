from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from academics.models import Course, Olympiad, Session
from .models import Profile, Teacher


class StaffRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("registrar", is_staff=True)
        cls.student = User.objects.create_user("0012345678", password="old-student-password")
        cls.instructor = User.objects.create_user("09120001111", password="old-teacher-password")
        cls.course = Course.objects.create(name="کمپ", semester=1404)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        cls.other = Olympiad.objects.create(name="فیزیک")

    def setUp(self):
        self.client = APIClient()
        self.client.force_login(self.staff)
        self.profiles = reverse("staff-profile-list")
        self.teachers = reverse("staff-teacher-list")
        self.enrollment = {"national_code": self.student.username, "course": self.course.pk, "olympiad": self.subject.pk,
                           "first_name": "دانش‌پژوه", "grade": "دهم", "mobile_number": "09122222222"}
        self.assignment = {"mobile_number": self.instructor.username, "name": "مدرس", "olympiad": self.subject.pk}

    def grant(self, *permissions):
        self.staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="accounts", codename__in=permissions))

    def test_local_digits_in_logins_records_and_search(self):
        self.grant("add_profile", "view_profile", "add_teacher")
        localized = "۰۰١٢۳۴٥٦۷۸"
        result = self.client.post(self.profiles, {
            **self.enrollment, "national_code": localized, "year": "۱۴٠٤", "parent_mobile_number": "۰۹١٢۰۰۰۱۱۱۱",
            "gmail": "student۲٣@example.test",
        }, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        student = Profile.objects.get()
        self.assertEqual(student.gmail, "student23@example.test")
        self.assertEqual((student.user, student.national_code, student.year, student.parent_mobile_number),
                         (self.student, self.student.username, 1404, "09120001111"))
        self.assertEqual(self.client.get(self.profiles, {"search": localized}).json()["count"], 1)
        result = self.client.post(self.teachers, {**self.assignment, "mobile_number": "٠٩١٢٠٠٠١١١١"}, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(Teacher.objects.get().user, self.instructor)
        self.client.logout()
        result = self.client.post(reverse("session_login"), {"username": localized, "password": "old-student-password"},
                                  format="json")
        self.assertTrue(result.json()["authenticated"])

    def test_profile_lifecycle_existing_login_duplicate_and_visibility(self):
        self.grant("add_profile", "change_profile", "delete_profile")
        response = self.client.post(self.profiles, self.enrollment, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        row = Profile.objects.get()
        self.assertEqual((row.user, row.national_code), (self.student, "0012345678"))
        self.assertEqual(self.client.post(self.profiles, self.enrollment, format="json").status_code, 400)
        detail = reverse("staff-profile-detail", args=[row.pk])
        for payload in [{"national_code": "0098765432"}, {"user": self.instructor.pk}, {"password": "no"}]:
            self.assertEqual(self.client.patch(detail, payload, format="json").status_code, 400)
        response = self.client.patch(detail, {"year": 1404, "parent_mobile_number": "09123333333",
                                             "gmail": "student@example.test", "olympiad": None}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.client.get(detail).json()["parent_mobile_number"], "09123333333")
        listed = self.client.get(self.profiles, {"course": self.course.pk, "grade": "دهم", "olympiad": "none",
                                               "search": "09122222222"})
        self.assertEqual(listed.json()["count"], 1)
        self.assertNotIn("parent_mobile_number", listed.json()["results"][0])
        self.assertIn("no-store", listed["Cache-Control"])
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password("old-student-password"))
        self.assertFalse(Profile.objects.exists())
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("user_id", "action_flag")),
                         [(self.staff.pk, flag) for flag in (ADDITION, CHANGE, DELETION)])

    def test_exact_legacy_username_wins_and_ambiguous_alternatives_are_rejected(self):
        self.grant("add_profile")
        localized = User.objects.create_user("۰۰۱۲۳۴۵۶۷۸")
        conflict = self.client.post(self.profiles, {**self.enrollment, "national_code": "٠٠١٢٣٤٥٦٧٨"}, format="json")
        self.assertEqual(conflict.status_code, 400)
        self.assertFalse(Profile.objects.exists())
        response = self.client.post(self.profiles, {**self.enrollment, "national_code": localized.username}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Profile.objects.get().user, localized)
        self.assertEqual(response.json()["national_code"], localized.username)

    def test_teacher_memberships_and_protected_delete(self):
        self.grant("add_teacher", "change_teacher", "delete_teacher")
        first = self.client.post(self.teachers, self.assignment, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        second = self.client.post(self.teachers, {**self.assignment, "olympiad": self.other.pk}, format="json")
        self.assertEqual(second.status_code, 201)
        detail = reverse("staff-teacher-detail", args=[first.data["id"]])
        self.assertEqual(self.client.patch(detail, {"olympiad": self.other.pk}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(detail, {"name": "مدرس جدید"}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(detail, {"mobile_number": "09120002222"}, format="json").status_code, 400)
        rows = self.client.get(self.teachers, {"search": self.instructor.username, "olympiad": self.subject.pk}).json()
        self.assertEqual([r["id"] for r in rows["results"]], [first.data["id"]])
        self.assertEqual(self.client.delete(reverse("staff-teacher-detail", args=[second.data["id"]])).status_code, 204)
        Session.objects.create(course=self.course, teacher_id=first.data["id"], date="2026-03-21", number_of_session=1)
        self.assertEqual(self.client.delete(detail).status_code, 409)
        self.instructor.refresh_from_db()
        self.assertEqual(self.instructor.username, self.assignment["mobile_number"])
        self.assertTrue(self.instructor.check_password("old-teacher-password"))

    def test_unknown_and_malformed_identifiers_never_create_accounts(self):
        self.grant("add_profile", "add_teacher")
        initial = User.objects.count()
        for url, data, field, invalid in [
            (self.profiles, self.enrollment, "national_code", ["0099999999", 1234567890, "abcd"]),
            (self.teachers, self.assignment, "mobile_number", ["09129999999", 9121234567, "abc"]),
        ]:
            for identifier in invalid:
                result = self.client.post(url, {**data, field: identifier}, format="json")
                self.assertEqual(result.status_code, 400)
                self.assertIn(field, result.json())
        self.assertEqual(User.objects.count(), initial)
        self.assertFalse(Profile.objects.exists())
        self.assertFalse(Teacher.objects.exists())

    def test_same_student_can_join_another_course_and_conflicting_edit_preserves_both(self):
        self.grant("add_profile", "change_profile")
        first = self.client.post(self.profiles, self.enrollment, format="json")
        other_course = Course.objects.create(name="دوره دوم", semester=1405)
        second = self.client.post(self.profiles, {**self.enrollment, "course": other_course.pk}, format="json")
        self.assertEqual((first.status_code, second.status_code), (201, 201))
        detail = reverse("staff-profile-detail", args=[second.data["id"]])
        conflict = self.client.patch(detail, {"course": self.course.pk, "school": "مدرسه"}, format="json")
        self.assertEqual(conflict.status_code, 400)
        self.assertEqual(Profile.objects.filter(user=self.student).count(), 2)
        self.assertEqual(Profile.objects.get(pk=second.data["id"]).course_id, other_course.pk)
        self.assertIsNone(Profile.objects.get(pk=second.data["id"]).school)

    def test_classic_import_requires_profile_add_and_change(self):
        self.grant("add_profile")
        url = reverse("admin:profile_upload_excel")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.grant("change_profile")
        self.assertEqual(self.client.get(url).status_code, 200)

    @override_settings(REACT_PORTAL_ENABLED=True)
    def test_model_permissions_navigation_and_csrf(self):
        self.grant("add_teacher", "view_profile")
        self.assertEqual(self.client.get(self.teachers).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff-teacher-choices")).status_code, 200)
        self.assertEqual(self.client.get(self.profiles).status_code, 200)
        self.assertEqual(self.client.post(self.profiles, self.enrollment, format="json").status_code, 403)
        links = [link["href"] for link in self.client.get(reverse("session_info")).json()["navigation"]]
        for name in ("staff_profiles", "staff_teachers"):
            self.assertIn(reverse(name), links)
        self.assertEqual(self.client.get(reverse("admin:profile_upload_excel")).status_code, 403)
        protected = APIClient(enforce_csrf_checks=True)
        protected.force_login(self.staff)
        self.assertEqual(protected.post(self.teachers, self.assignment, format="json").status_code, 403)
        token = protected.get(reverse("session_info")).json()["csrfToken"]
        pk = protected.post(self.teachers, self.assignment, format="json", HTTP_X_CSRFTOKEN=token).json()["id"]
        detail = reverse("staff-teacher-detail", args=[pk])
        self.assertEqual(self.client.get(detail).status_code, 403)
        self.assertEqual(self.client.patch(detail, {"name": "x"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(detail).status_code, 403)
        self.client.force_login(self.student)
        for route in ["staff_profiles", "staff_teachers", "staff-profile-list", "staff-teacher-choices"]:
            self.assertEqual(self.client.get(reverse(route)).status_code, 403)

    def test_legacy_identifiers_and_duplicate_records_can_still_be_edited(self):
        self.grant("change_teacher", "change_profile")
        legacy = User.objects.create_user("legacy-login")
        profile = Profile.objects.create(user=legacy, course=self.course, national_code="old-id")
        Profile.objects.create(user=legacy, course=self.course, national_code="old-id")
        teacher = Teacher.objects.create(user=legacy, name="old")
        for model, row, change in [("profile", profile, {"school": "مدرسه"}), ("teacher", teacher, {"name": "مدرس"})]:
            res = self.client.patch(reverse("staff-" + model + "-detail", args=[row.pk]), change, format="json")
            self.assertEqual(res.status_code, 200, res.data)
            row.refresh_from_db()
            self.assertEqual(row.user_id, legacy.pk)
        response = self.client.put(reverse("staff-teacher-detail", args=[teacher.pk]),
                                   {"name": "نام جدید", "mobile_number": legacy.username}, format="json")
        self.assertEqual(response.status_code, 200, response.data)

    def test_classic_forms_link_existing_logins_without_resetting_or_reassigning(self):
        self.grant("add_teacher", "change_teacher", "add_profile", "change_profile")
        for model, data, field, user in [(Profile, self.enrollment, "national_code", self.student),
                                          (Teacher, self.assignment, "mobile_number", self.instructor)]:
            name = model._meta.model_name
            url = reverse("admin:accounts_" + name + "_add")
            invalid = self.client.post(url, {**data, field: "9" * len(user.username)})
            self.assertEqual(invalid.status_code, 200)
            self.assertIn(field, invalid.context["adminform"].form.errors)
            self.assertFalse(User.objects.filter(username="9" * len(user.username)).exists())
            self.assertEqual(self.client.post(url, data).status_code, 302)
            row = model.objects.get()
            original = user.password
            change = reverse("admin:accounts_" + name + "_change", args=[row.pk])
            response = self.client.post(change, {**data, field: "8" * len(user.username), "user": self.staff.pk})
            self.assertEqual(response.status_code, 302)
            row.refresh_from_db()
            user.refresh_from_db()
            self.assertEqual(row.user_id, user.pk)
            self.assertEqual(user.password, original)
