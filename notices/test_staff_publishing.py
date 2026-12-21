from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from academics.models import Course, Olympiad
from accounts.models import Profile, Teacher
from .models import Notice, TeacherNotice


class StaffPublishingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("publisher", is_staff=True)
        cls.course = Course.objects.create(name="کمپ", semester=1404)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        cls.student = User.objects.create_user("0000000001")
        cls.teacher = User.objects.create_user("09120000000")
        Profile.objects.create(user=cls.student, course=cls.course, olympiad=cls.subject, national_code=cls.student.username)
        Teacher.objects.create(user=cls.teacher, name="مدرس", olympiad=cls.subject)
        cls.outsider = User.objects.create_user("0000000002")
        Profile.objects.create(user=cls.outsider, course=cls.course, national_code=cls.outsider.username)

    def setUp(self):
        self.client.force_login(self.staff)
        self.student_url = reverse("staff-notice-list")
        self.teacher_url = reverse("staff-teachernotice-list")

    def grant(self, *permissions):
        self.staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="notices", codename__in=permissions))

    def publish(self, url, audience, text="زمان برگزاری تغییر کرد"):
        return self.client.post(url, {"text": text, "audience": audience}, content_type="application/json")

    def test_local_digits_deliver_to_one_recipient_and_preserve_prose(self):
        self.grant("add_notice")
        sent = self.publish(self.student_url, {"type": "individual", "recipient": "۰۰۰۰۰۰۰۰٠١"}, "جلسه ۱۲")
        self.assertEqual(sent.status_code, 201)
        self.assertEqual(Notice.objects.get().text, "جلسه ۱۲")
        self.assertEqual(self.feed_ids(self.student, "notice_api"), [sent.json()["id"]])
        self.assertEqual(self.feed_ids(self.outsider, "notice_api"), [])

    def feed_ids(self, user, route):
        reader = Client()
        reader.force_login(user)
        items = reader.get(reverse(route)).json()["results"]
        for item in items:
            self.assertEqual(set(item), {"id", "createdAt", "text", "link"})
        return [item["id"] for item in items]

    def test_student_delivery_retarget_and_audit(self):
        self.grant("add_notice", "change_notice", "delete_notice")
        response = self.publish(self.student_url, {"type": "group", "course": self.course.pk, "olympiad": self.subject.pk})
        self.assertEqual(response.status_code, 201)
        pk = response.json()["id"]
        self.assertEqual(self.feed_ids(self.student, "notice_api"), [pk])
        self.assertEqual(self.client.get(self.student_url, {"course": self.course.pk, "olympiad": self.subject.pk}).json()["count"], 1)
        self.assertEqual(self.feed_ids(self.outsider, "notice_api"), [])
        other = User.objects.create_user("editor", is_staff=True)
        other.user_permissions.set(self.staff.user_permissions.all())
        self.client.force_login(other)
        detail = reverse("staff-notice-detail", args=[pk])
        result = self.client.patch(detail, {"audience": {"type": "individual", "recipient": self.outsider.username}},
                                   content_type="application/json")
        self.assertEqual(result.status_code, 200)
        row = Notice.objects.get(pk=pk)
        self.assertEqual((row.user_national_code, row.course_id, row.olympiad_id), (self.outsider.username, None, None))
        self.assertEqual((row.created_by, row.updated_by), (self.staff, other))
        self.assertEqual(self.feed_ids(self.student, "notice_api"), [])
        self.assertEqual(self.feed_ids(self.outsider, "notice_api"), [pk])
        self.assertEqual(self.client.get(self.student_url, {"course": self.course.pk}).json()["count"], 0)
        self.assertEqual(self.client.get(self.student_url, {"search": self.outsider.username}).json()["count"], 1)
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(self.feed_ids(self.outsider, "notice_api"), [])
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("action_flag", flat=True)), [ADDITION, CHANGE, DELETION])

    def test_distinct_legacy_recipients_do_not_share_an_individual_notice(self):
        self.grant("add_notice")
        legacy = User.objects.create_user("۰۰۰۰۰۰۰۰۰۱")
        conflict = self.publish(self.student_url, {"type": "individual", "recipient": "٠٠٠٠٠٠٠٠٠١"})
        self.assertEqual(conflict.status_code, 400)
        sent = self.publish(self.student_url, {"type": "individual", "recipient": legacy.username})
        self.assertEqual(self.feed_ids(legacy, "notice_api"), [sent.json()["id"]])
        self.assertEqual(self.feed_ids(self.student, "notice_api"), [])

    def test_teacher_scope_and_legacy_mixed_target(self):
        self.grant("change_teachernotice", "add_teachernotice")
        other = User.objects.create_user("09121111111")
        Teacher.objects.create(user=other, name="همکار", olympiad=self.subject)
        legacy = TeacherNotice.objects.create(text="old", show_to_all=False, user_mobile_number=self.teacher.username, olympiad=self.subject)
        detail = reverse("staff-teachernotice-detail", args=[legacy.pk])
        response = self.client.patch(detail, {"text": "edited"}, content_type="application/json")
        self.assertEqual(response.json()["audience"], {"type": "individual", "recipient": self.teacher.username})
        self.assertEqual(self.feed_ids(other, "teacher_notice_api"), [])
        self.assertEqual(self.feed_ids(self.teacher, "teacher_notice_api"), [legacy.pk])
        response = self.client.patch(detail, {"audience": {"type": "group", "olympiad": self.subject.pk}}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.feed_ids(other, "teacher_notice_api"), [legacy.pk])
        broadcast = self.publish(self.teacher_url, {"type": "broadcast"}).json()["id"]
        self.assertEqual(self.feed_ids(self.teacher, "teacher_notice_api"), [broadcast, legacy.pk])
        self.assertEqual(self.feed_ids(self.student, "notice_api"), [])

    @override_settings(REACT_PORTAL_ENABLED=True)
    def test_permission_separation_add_only_and_csrf(self):
        self.grant("add_notice", "view_teachernotice")
        self.assertEqual(self.client.get(self.student_url).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff-notice-targets")).json()["courses"][0]["id"], self.course.pk)
        self.assertNotIn("courses", self.client.get(reverse("staff-teachernotice-targets")).json())
        self.assertEqual(self.client.get(self.teacher_url).status_code, 200)
        self.assertEqual(self.publish(self.teacher_url, {"type": "broadcast"}).status_code, 403)
        links = self.client.get(reverse("session_info")).json()["navigation"]
        self.assertIn(reverse("staff_notices"), [item["href"] for item in links])
        self.assertIn(reverse("staff_teacher_notices"), [item["href"] for item in links])
        with override_settings(REACT_PORTAL_ENABLED=False):
            self.assertRedirects(self.client.get(reverse("staff_notices")), reverse("admin:notices_notice_add"), fetch_redirect_response=False)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        data = {"text": "demo", "audience": {"type": "broadcast"}}
        self.assertEqual(client.post(self.student_url, data, content_type="application/json").status_code, 403)
        token = client.get(reverse("session_info")).json()["csrfToken"]
        pk = client.post(self.student_url, data, content_type="application/json", HTTP_X_CSRFTOKEN=token).json()["id"]
        detail = reverse("staff-notice-detail", args=[pk])
        self.assertEqual(self.client.get(detail).status_code, 403)
        self.assertEqual(self.client.patch(detail, {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.delete(detail).status_code, 403)
        self.client.force_login(self.student)
        for route in ["staff_notices", "staff-notice-list", "staff-notice-targets", "staff-teachernotice-list"]:
            self.assertEqual(self.client.get(reverse(route)).status_code, 403)

    def test_invalid_targets_and_read_only_fields(self):
        self.grant("add_notice", "add_teachernotice")
        for url, audience in [
            (self.student_url, {"type": "group"}),
            (self.student_url, {"type": "group", "course": self.course.pk + 100}),
            (self.teacher_url, {"type": "group", "course": self.course.pk}),
            (self.teacher_url, {"type": "individual", "recipient": 9120000000}),
            (self.student_url, {"type": "individual", "recipient": "123"}),
            (self.student_url, {"type": "broadcast", "recipient": self.student.username}),
        ]:
            with self.subTest(audience=audience):
                response = self.publish(url, audience)
                self.assertIn("audience", response.json())
                self.assertEqual(response.status_code, 400)
        for payload, field in [({"text": "x"}, "audience"),
                               ({"text": "x", "audience": {"type": "broadcast"}, "created_by": 1}, "created_by"),
                               ({"text": "x", "audience": {"type": "broadcast"}, "link": "ftp://example.com"}, "link")]:
            result = self.client.post(self.student_url, payload, content_type="application/json")
            self.assertEqual(result.status_code, 400)
            self.assertIn(field, result.json())
        self.assertFalse(Notice.objects.exists())
        self.assertFalse(TeacherNotice.objects.exists())

    def test_search_pagination_and_audience_filters(self):
        self.grant("view_notice")
        Notice.objects.bulk_create([Notice(text="word", show_to_all=True) for _ in range(26)])
        Notice.objects.update(created_at=Notice.objects.first().created_at)
        Notice.objects.create(text="other", show_to_all=False)
        Notice.objects.create(text="individual", show_to_all=False, user_national_code=self.student.username, course=self.course)
        first = self.client.get(self.student_url, {"search": "word", "audience": "broadcast"})
        self.assertIn("no-store", first["Cache-Control"])
        second = self.client.get(self.student_url, {"search": "word", "audience": "broadcast", "page": 2})
        ids = [row["id"] for row in first.json()["results"] + second.json()["results"]]
        self.assertEqual(len(set(ids)), 26)
        self.assertEqual(ids, sorted(ids, reverse=True))
        for scope, count in [("unassigned", 1), ("group", 0), ("individual", 1)]:
            self.assertEqual(self.client.get(self.student_url, {"audience": scope}).json()["count"], count)
