from django.contrib.auth.models import Permission, User
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import Course, ImportantFile, Olympiad
from notices.models import CourseNotice, Notice, TeacherNotice
from .models import Profile, Teacher


@override_settings(REACT_PORTAL_ENABLED=False)
class PortalBaselineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user("test-student", password="fixture-password")
        cls.teacher = User.objects.create_user("test-teacher")
        cls.staff = User.objects.create_user("test-staff", is_staff=True)
        cls.staff.user_permissions.add(Permission.objects.get(
            content_type__app_label="academics", codename="view_course",
        ))
        subject = Olympiad.objects.create(name="نمونه")
        course = Course.objects.create(name="کمپ طلاگیری", semester=1404)
        support = Course.objects.create(name="رفع اشکال کمپ طلاگیری", semester=1404)
        course.support_course = support
        course.save(update_fields=["support_course"])
        Profile.objects.create(user=cls.student, course=course, olympiad=subject, national_code="0000000000")
        instructor = Teacher.objects.create(user=cls.teacher, name="مدرس نمونه", olympiad=subject)
        CourseNotice.objects.create(
            teacher=instructor, course=course, olympiad=subject, topic="Weekly seminar",
            start_date="2026-12-05", repeat_weekly=True, starts_at="10:00", ends_at="11:00",
        )
        Notice.objects.create(text="Student course announcement", show_to_all=False, course=course, olympiad=subject)
        TeacherNotice.objects.create(text="Teacher announcement", show_to_all=False, olympiad=subject)
        ImportantFile.objects.create(course=support, olympiad=subject, title="Support worksheet",
                                     number_of_file=1, file="files/sample.pdf")

    def test_student_login_feed_and_logout(self):
        self.assertRedirects(self.client.get(reverse("home")), reverse("login"))
        response = self.client.post(reverse("login"), {
            "username": self.student.username, "password": "fixture-password",
        }, follow=True)
        self.assertEqual(response.resolver_match.url_name, "notice")
        self.assertContains(response, "Student course announcement")
        self.client.post(reverse("logout"))
        self.assertRedirects(self.client.get(reverse("home")), reverse("login"))

    def test_student_can_read_support_course_material(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("sessions"))
        self.assertContains(response, "Support worksheet")
        self.assertContains(response, "files/sample.pdf")

    def test_teacher_lands_on_teacher_feed(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("home"), follow=True)
        self.assertEqual(response.resolver_match.url_name, "teacher_notice")
        self.assertContains(response, "Teacher announcement")

    def test_student_calendar_displays_next_weekly_occurrence(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("student_calendar"), {"view": "day", "date": "2026-12-12"})
        self.assertContains(response, "Weekly seminar")

    def test_staff_can_open_home_after_admin_login(self):
        self.staff.set_password("fixture-password")
        self.staff.save(update_fields=["password"])
        login = self.client.post(reverse("admin:login"), {
            "username": self.staff.username, "password": "fixture-password", "next": reverse("admin:index"),
        })
        self.assertRedirects(login, reverse("admin:index"))
        Notice.objects.create(text="Public announcement", show_to_all=True)
        response = self.client.get(reverse("home"), follow=True)
        self.assertEqual(response.redirect_chain, [(reverse("notice"), 302)])
        self.assertContains(response, "Public announcement")
        self.assertNotContains(response, "Student course announcement")
        self.assertContains(response, f'href="{reverse("admin:index")}"')
        self.assertContains(response, f'href="{reverse("sessions")}"')
        self.assertContains(self.client.get(reverse("sessions")), "Support worksheet")

    def test_staff_can_view_courses_with_view_permission(self):
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("admin:academics_course_changelist")), "کمپ طلاگیری")
        self.assertEqual(self.client.get(reverse("admin:academics_course_add")).status_code, 403)
