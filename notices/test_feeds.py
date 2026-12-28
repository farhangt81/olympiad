from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from academics.models import Course, Olympiad
from accounts.models import Profile, Teacher
from olympiad.test_portal_release import sample_build
from .models import Notice, TeacherNotice


class NoticeFeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("0000000001")
        cls.course = Course.objects.create(name="دوره", semester=1404)
        cls.subject = Olympiad.objects.create(name="ریاضی")
        Profile.objects.create(user=cls.user, course=cls.course, olympiad=cls.subject, national_code=cls.user.username)
        cls.teacher = User.objects.create_user("teacher")
        Teacher.objects.create(user=cls.teacher, name="مدرس", olympiad=cls.subject)

    def test_student_audiences_and_classic_parity(self):
        other_course = Course.objects.create(name="دیگر", semester=1405)
        Profile.objects.create(user=self.user, course=other_course, national_code=self.user.username)
        targets = [
            {"show_to_all": True}, {"user_national_code": self.user.username},
            {"course": self.course}, {"olympiad": self.subject}, {"course": self.course, "olympiad": self.subject},
        ]
        for n, target in enumerate(targets):
            Notice.objects.create(**({"show_to_all": False, "text": f"visible-{n}"} | target))
        for target in [{}, {"user_national_code": "0000000002"}, {"course": other_course, "olympiad": self.subject}]:
            Notice.objects.create(show_to_all=False, text="excluded-notice", **target)
        self.client.force_login(self.user)
        response = self.client.get(reverse("notice_api"))
        self.assertIn("no-store", response["Cache-Control"])
        items = response.json()["results"]
        self.assertEqual([n["text"] for n in items], [f"visible-{n}" for n in reversed(range(5))])
        self.assertEqual(set(items[0]), {"id", "text", "link", "createdAt"})
        classic = self.client.get(reverse("classic_notice"))
        self.assertNotContains(classic, "excluded-notice")
        self.assertContains(classic, "visible-", count=5)

    def test_staff_without_enrollments_see_only_broadcasts_and_their_own_notices(self):
        staff = User.objects.create_user("0000000002", is_staff=True)
        admin = User.objects.create_user("0000000003", is_staff=True, is_superuser=True)
        public = Notice.objects.create(text="broadcast", show_to_all=True)
        personal = {
            user.pk: Notice.objects.create(text="personal", show_to_all=False, user_national_code=user.username)
            for user in (staff, admin, self.user)
        }
        for target in ({"course": self.course}, {"olympiad": self.subject},
                       {"course": self.course, "olympiad": self.subject}, {}):
            Notice.objects.create(text="unrelated", show_to_all=False, **target)

        static = Path(self.enterContext(TemporaryDirectory()))
        sample_build(static / "portal")
        for account in (staff, admin):
            with self.subTest(superuser=account.is_superuser):
                self.client.force_login(account)
                expected = [personal[account.pk].pk, public.pk]
                with self.settings(REACT_PORTAL_ENABLED=False):
                    for route in ("notice", "classic_notice"):
                        page = self.client.get(reverse(route))
                        self.assertEqual(page.status_code, 200)
                        self.assertEqual([item.pk for item in page.context["notices"]], expected)
                with self.settings(REACT_PORTAL_ENABLED=True, REACT_STUDENT_NOTICES_ENABLED=True,
                                   DEBUG=False, STATIC_ROOT=static):
                    self.assertContains(self.client.get(reverse("notice")), 'data-screen="notices"')
                    feed = self.client.get(reverse("notice_api"))
                    self.assertEqual(feed.status_code, 200)
                    self.assertEqual([item["id"] for item in feed.json()["results"]], expected)
                for route in ("teacher_notice", "classic_teacher_notice", "teacher_notice_api"):
                    self.assertEqual(self.client.get(reverse(route)).status_code, 403)

    def test_teacher_memberships_and_role_boundaries(self):
        more = Olympiad.objects.create(name="دیگر")
        Teacher.objects.create(user=self.teacher, name="مدرس", olympiad=more)
        for kwargs in [{"show_to_all": True}, {"olympiad": self.subject}, {"olympiad": more},
                       {"user_mobile_number": self.teacher.username}]:
            TeacherNotice.objects.create(**({"show_to_all": False, "text": "visible"} | kwargs))
        TeacherNotice.objects.create(show_to_all=False, text="private", user_mobile_number="other")
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse("teacher_notice_api")).json()["count"], 4)
        for name in ["notice_api", "notice", "classic_notice"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.client.force_login(self.user)
        for name in ["teacher_notice_api", "teacher_notice", "classic_teacher_notice"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        Teacher.objects.create(user=self.user, name="dual", olympiad=self.subject)
        self.assertEqual(self.client.get(reverse("teacher_notice_api")).json()["count"], 2)
        self.assertEqual(self.client.get(reverse("notice_api")).status_code, 200)

    def test_named_recipient_takes_precedence_over_a_matching_group(self):
        nonmember = User.objects.create_user("other")
        Teacher.objects.create(user=nonmember, name="other teacher")
        student_notice = Notice.objects.create(show_to_all=False, text="named student only",
                                              user_national_code="0000000002", course=self.course)
        instructor_notice = TeacherNotice.objects.create(show_to_all=False, text="named teacher only",
                                                        user_mobile_number=nonmember.username, olympiad=self.subject)
        for account, route, expected_ids in [
            (self.user, "notice_api", []),
            (User.objects.create_user("0000000002"), "notice_api", [student_notice.pk]),
            (self.teacher, "teacher_notice_api", []),
            (nonmember, "teacher_notice_api", [instructor_notice.pk]),
        ]:
            self.client.force_login(account)
            self.assertEqual([item["id"] for item in self.client.get(reverse(route)).json()["results"]], expected_ids)
            classic_route = "classic_notice" if route == "notice_api" else "classic_teacher_notice"
            classic = self.client.get(reverse(classic_route))
            self.assertEqual([item.pk for item in classic.context["notices"]], expected_ids)

    def test_pagination_and_authentication(self):
        for name in ["notice_api", "teacher_notice_api", "materials_api"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        Notice.objects.bulk_create([Notice(text=str(i), show_to_all=True) for i in range(21)])
        Notice.objects.update(created_at=Notice.objects.first().created_at)
        self.client.force_login(self.user)
        first = self.client.get(reverse("notice_api")).json()
        second = self.client.get(reverse("notice_api"), {"page": 2}).json()
        self.assertEqual([n["text"] for n in first["results"] + second["results"]], [str(i) for i in reversed(range(21))])
        self.assertIsNotNone(first["next"])
        self.assertIsNone(second["next"])
