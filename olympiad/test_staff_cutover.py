from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth.models import Permission, User
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import Course, Session
from accounts.models import Profile, Teacher
from notices.models import CourseNotice
from .test_portal_release import sample_build


class StaffCutoverTests(TestCase):
    # Flag, canonical page, classic admin model, React configuration element, API list
    screens = (
        ("COURSES", "staff_courses", "academics_course", "staff-catalog", "staff-course-list"),
        ("OLYMPIADS", "staff_olympiads", "academics_olympiad", "staff-catalog", "staff-olympiad-list"),
        ("SESSIONS", "staff_sessions", "academics_session", "staff-materials", "staff-session-list"),
        ("IMPORTANT_FILES", "staff_important_files", "academics_importantfile", "staff-materials", "staff-importantfile-list"),
        ("PROFILES", "staff_profiles", "accounts_profile", "staff-records", "staff-profile-list"),
        ("TEACHERS", "staff_teachers", "accounts_teacher", "staff-records", "staff-teacher-list"),
        ("STUDENT_NOTICES", "staff_notices", "notices_notice", "staff-publishing", "staff-notice-list"),
        ("TEACHER_NOTICES", "staff_teacher_notices", "notices_teachernotice", "staff-publishing", "staff-teachernotice-list"),
        ("CALENDAR", "staff_calendar", "notices_coursenotice", "staff-schedule", "staff-schedule-list"),
    )

    @classmethod
    def setUpTestData(cls):
        cls.viewer = User.objects.create_user("viewer", is_staff=True)
        cls.creator = User.objects.create_user("creator", is_staff=True)
        cls.staff = User.objects.create_user("limited-staff", is_staff=True)
        for _, _, admin_model, _, _ in cls.screens:
            app, model = admin_model.split("_")
            for user, action in [(cls.viewer, "view"), (cls.creator, "add")]:
                user.user_permissions.add(Permission.objects.get(content_type__app_label=app, codename=f"{action}_{model}"))
        cls.teacher = Teacher.objects.create(name="Instructor", user=User.objects.create_user("teacher"))
        course = Course.objects.create(name="Spring", semester=1405)
        cls.profile = Profile.objects.create(user=User.objects.create_user("student"), national_code="0000000001", course=course)
        cls.session = Session.objects.create(course=course, teacher=cls.teacher, date="2026-03-21", number_of_session=1)
        cls.series = CourseNotice.objects.create(course=course, start_date="2026-03-21", starts_at="10:00", ends_at="12:00",
                                                teacher=cls.teacher, topic="Bookmarked class")

    def setUp(self):
        static = Path(self.enterContext(TemporaryDirectory()))
        sample_build(static / "portal")
        self.enterContext(override_settings(DEBUG=False, STATIC_ROOT=static, REACT_PORTAL_ENABLED=True,
                                           **{f"REACT_STAFF_{key}_ENABLED": True for key, *_ in self.screens}))

    def test_each_screen_can_roll_back_and_return_with_the_same_session(self):
        self.client.force_login(self.viewer)
        for key, route, admin_model, element, api in self.screens:
            with self.subTest(key=key):
                url = reverse(route)
                with override_settings(**{f"REACT_STAFF_{key}_ENABLED": False}):
                    destination = "course_notice_calendar" if key == "CALENDAR" else admin_model + "_changelist"
                    self.assertRedirects(self.client.get(url), reverse("admin:" + destination))
                    links = self.client.get(reverse("session_info")).json()["navigation"]
                    self.assertIn(url, [item["href"] for item in links])
                    params = {"from": "2026-03-21", "to": "2026-03-28"} if key == "CALENDAR" else {}
                    self.assertEqual(self.client.get(reverse(api), params).status_code, 200)
                    for other, page, _, marker, _ in self.screens:
                        if other != key:
                            self.assertContains(self.client.get(reverse(page)), f'id="{marker}"')
                self.assertContains(self.client.get(url), f'id="{element}"')

    @override_settings(REACT_PORTAL_ENABLED=False)
    def test_master_rollback_and_add_only_destinations(self):
        self.client.force_login(self.creator)
        for _, route, admin_model, _, api in self.screens:
            with self.subTest(route=route):
                self.assertRedirects(self.client.get(reverse(route)), reverse("admin:" + admin_model + "_add"))
                self.assertEqual(self.client.get(reverse(api)).status_code, 403)

    def test_authentication_and_model_permissions_apply_before_dispatch(self):
        for key, route, _, _, _ in self.screens:
            with self.subTest(key=key), override_settings(**{f"REACT_STAFF_{key}_ENABLED": False}):
                url = reverse(route)
                self.client.logout()
                self.assertRedirects(self.client.get(url), reverse("login", query={"next": url}),
                                     fetch_redirect_response=False)
                self.client.force_login(self.staff)
                self.assertEqual(self.client.get(url).status_code, 403)

    @override_settings(REACT_STAFF_CALENDAR_ENABLED=False)
    def test_calendar_keeps_week_and_enforces_read_only_access_in_admin(self):
        self.client.force_login(self.viewer)
        url = reverse("staff_calendar", query={"date": "2026-03-24"})
        classic = self.client.get(url, follow=True)
        self.assertContains(classic, "Bookmarked class")
        self.assertNotContains(classic, reverse("admin:notices_coursenotice_add"))
        occurrence = reverse("admin:course_notice_occurrence", query={"series": self.series.pk, "date": "2026-03-21"})
        detail = self.client.get(occurrence)
        self.assertContains(detail, "Bookmarked class")
        self.assertNotContains(detail, 'name="action"')
        self.assertEqual(self.client.post(occurrence, {"action": "delete_this"}).status_code, 403)
        with override_settings(REACT_STAFF_CALENDAR_ENABLED=True):
            react = self.client.get(url)
            self.assertEqual(react.context["schedule"]["window"]["start"], "2026-03-21")
            self.assertEqual(react.context["classic_url"], classic.redirect_chain[0][0])

        for action, destination in [("add", "add"), ("view", "changelist")]:
            with self.subTest(action=action):
                self.staff.user_permissions.set([Permission.objects.get(codename=f"{action}_coursenoticecolor")])
                self.client.force_login(self.staff)
                self.assertRedirects(self.client.get(url), reverse("admin:notices_coursenoticecolor_" + destination))
                self.assertEqual(self.client.get(reverse("admin:course_notice_calendar")).status_code, 403)
                self.assertEqual(self.client.get(occurrence).status_code, 403)

    def test_classic_read_only_record_details(self):
        self.client.force_login(self.viewer)
        for record in (self.profile, self.teacher, self.series, self.session):
            with self.subTest(model=record._meta.model_name):
                url = reverse(f"admin:{record._meta.app_label}_{record._meta.model_name}_change", args=[record.pk])
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_staff_edits_survive_a_round_trip_through_classic(self):
        self.staff.user_permissions.set(Permission.objects.filter(
            content_type__app_label="academics", codename__in=("add_course", "change_course")))
        self.client.force_login(self.staff)
        course = {"name": "First name", "semester": 1405}
        created = self.client.post(reverse("staff-course-list"), course, content_type="application/json")
        self.assertEqual(created.status_code, 201)
        pk = created.json()["id"]
        with override_settings(REACT_STAFF_COURSES_ENABLED=False):
            listing = self.client.get(reverse("staff_courses"), follow=True)
            edit = reverse("admin:academics_course_change", args=[pk])
            self.assertContains(listing, edit)
            update = self.client.post(edit, {**course, "name": "Revised name", "_save": "Save"})
            self.assertRedirects(update, reverse("admin:academics_course_changelist"))
        self.assertContains(self.client.get(reverse("staff_courses")), 'id="staff-catalog"')
        row = self.client.get(reverse("staff-course-detail", args=[pk])).json()
        self.assertEqual((row["id"], row["name"]), (pk, "Revised name"))
