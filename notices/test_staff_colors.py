from unittest.mock import patch

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from academics.models import Course, Olympiad
from accounts.models import Profile, Teacher
from .admin import CourseNoticeColorForm
from .models import CourseNotice, CourseNoticeColor


class StaffColorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("scheduler", is_staff=True)
        cls.student = User.objects.create_user("learner")
        cls.course = Course.objects.create(name="Spring", semester=1405)
        cls.other_course = Course.objects.create(name="Spring", semester=1404)
        cls.subject = Olympiad.objects.create(name="Math")
        cls.teacher = Teacher.objects.create(name="Teacher", user=User.objects.create_user("teacher"))
        cls.url = reverse("staff-calendar-color-list")
        for topic, course, subject in (("general", cls.course, None), ("math", cls.course, cls.subject),
                                      ("other", cls.other_course, cls.subject), ("unassigned", None, cls.subject)):
            CourseNotice.objects.create(course=course, olympiad=subject, teacher=cls.teacher, topic=topic,
                                        start_date="2026-03-21", starts_at="09:00", ends_at="10:00")
            if course:
                Profile.objects.create(user=cls.student, course=course, olympiad=subject, national_code="0000000001")

    def setUp(self):
        self.client.force_login(self.staff)

    def grant(self, *codenames):
        self.staff.user_permissions.add(*Permission.objects.filter(content_type__app_label="notices", codename__in=codenames))

    def create(self, **fields):
        return self.client.post(self.url, {"course": self.course.pk, "olympiad": None, "bg_color": "#abcdef"} | fields,
                                content_type="application/json")

    def write(self, row, fields=None):
        url = reverse("staff-calendar-color-detail", args=[row["id"]])
        kwargs = {"HTTP_IF_MATCH": '"' + row["version"] + '"', "content_type": "application/json"}
        if fields is None:
            return self.client.delete(url, **kwargs)
        return self.client.patch(url, fields, **kwargs)

    def calendars(self, client, route):
        response = client.get(reverse(route), {"from": "2026-03-21", "to": "2026-03-22"})
        self.assertEqual(response.status_code, 200, response.content)
        return {r["topic"]: r["color"] for r in response.json()["events"]}

    def test_calendar_precedence_changes_removals_and_history(self):
        self.grant("add_coursenoticecolor", "change_coursenoticecolor", "delete_coursenoticecolor", "view_coursenotice")
        reader = Client()
        reader.force_login(self.student)
        default = self.create().json()
        self.assertEqual(default["bg_color"], "#ABCDEF")
        override = self.create(olympiad=self.subject.pk, bg_color="#123456").json()
        self.create(course=None, bg_color="#332211")
        expected = {"math": "#123456", "general": "#ABCDEF", "other": None}
        self.assertEqual(self.calendars(reader, "calendar_api"), expected)
        self.assertEqual(self.calendars(self.client, "staff-schedule-list"), expected | {"unassigned": "#332211"})
        changed = self.write(override, {"bg_color": "#000000"})
        self.assertEqual(changed.status_code, 200, changed.content)
        self.assertEqual(self.calendars(reader, "calendar_api")["math"], "#000000")
        self.assertEqual(self.write(override).status_code, 412)
        self.assertEqual(self.write(changed.json()).status_code, 204)
        self.assertEqual(self.calendars(reader, "calendar_api")["math"], "#ABCDEF")
        self.assertEqual(self.write(default).status_code, 204)
        self.assertEqual(self.calendars(reader, "calendar_api"), dict.fromkeys(expected))
        self.assertEqual(list(LogEntry.objects.filter(user=self.staff).order_by("pk").values_list("action_flag", flat=True)),
                         [ADDITION, ADDITION, ADDITION, CHANGE, DELETION, DELETION])

    def test_validation_duplicate_scopes_and_legacy_rows(self):
        self.grant("add_coursenoticecolor", "change_coursenoticecolor", "delete_coursenoticecolor", "view_coursenotice")
        for invalid in ("blue", "#abcd", "#12GG22", "#1234567"):
            self.assertEqual(self.create(bg_color=invalid).status_code, 400)
        for data in ({"course": -1}, {"olympiad": -1}, {"unknown": "ignored"}):
            self.assertEqual(self.create(**data).status_code, 400)
        default = self.create().json()
        self.assertEqual(self.create().status_code, 400)
        subject = self.create(olympiad=self.subject.pk).json()
        self.assertEqual(self.create(olympiad=self.subject.pk).status_code, 400)
        self.assertEqual(self.write(subject, {"olympiad": None}).status_code, 400)
        self.assertEqual(self.create(course=None).status_code, 201)
        self.assertEqual(self.create(course=None).status_code, 400)
        newer = CourseNoticeColor.objects.create(course=self.course, bg_color="#998877")
        self.assertEqual(self.calendars(self.client, "staff-schedule-list")["general"], newer.bg_color)
        row = self.client.get(reverse("staff-calendar-color-detail", args=[newer.pk])).json()
        self.assertEqual(self.write(row).status_code, 204)
        self.assertEqual(self.calendars(self.client, "staff-schedule-list")["general"], default["bg_color"])
        form = CourseNoticeColorForm(data={"course": self.course.pk, "olympiad": "", "bg_color": "#123456"})
        self.assertFalse(form.is_valid())

    @override_settings(REACT_PORTAL_ENABLED=True)
    def test_color_only_navigation_and_separate_permissions(self):
        self.grant("view_coursenotice")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.create().status_code, 403)
        self.staff.user_permissions.clear()
        self.grant("add_coursenoticecolor")
        links = self.client.get(reverse("session_info")).json()["navigation"]
        self.assertIn(reverse("staff_calendar"), [link["href"] for link in links])
        self.assertEqual(self.client.get(reverse("staff-calendar-color-choices")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staff-schedule-list")).status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        with override_settings(REACT_PORTAL_ENABLED=False):
            self.assertRedirects(self.client.get(reverse("staff_calendar")), reverse("admin:notices_coursenoticecolor_add"),
                                 fetch_redirect_response=False)
        row = self.create().json()
        self.assertEqual(self.write(row, {"bg_color": "#123456"}).status_code, 403)
        self.assertEqual(self.write(row).status_code, 403)
        self.grant("change_coursenoticecolor")
        self.assertEqual(self.client.get(self.url).json()["count"], 1)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.staff)
        self.assertEqual(strict.post(self.url, {}, content_type="application/json").status_code, 403)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff-calendar-color-choices")).status_code, 403)

    def test_change_conflicts_and_audit_failure_roll_back(self):
        self.grant("add_coursenoticecolor", "change_coursenoticecolor")
        row = self.create().json()
        url = reverse("staff-calendar-color-detail", args=[row["id"]])
        self.assertEqual(self.client.patch(url, {"bg_color": "#123456"}, content_type="application/json").status_code, 412)
        updated = self.write(row, {"course": self.other_course.pk}).json()
        self.assertEqual(self.write(row, {"course": self.course.pk}).status_code, 412)
        with patch.object(LogEntry.objects, "log_actions", side_effect=RuntimeError("audit failure")):
            with self.assertRaisesMessage(RuntimeError, "audit failure"):
                self.write(updated, {"bg_color": "#123456"})
        self.assertEqual(self.client.get(url).json(), updated)
