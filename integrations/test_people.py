from django.contrib.auth.models import User

from academics.materials import material_groups
from academics.models import Course, Olympiad, Session
from accounts.models import Profile, Teacher
from notices.calendar import student_series
from notices.models import CourseNotice, CourseNoticeMove, CourseNoticeOverride
from .identity import student_id, teacher_id
from .test_base import IntegrationTestCase


class DirectoryTests(IntegrationTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.user = User.objects.create_user("0012345678")
        cls.teacher = Teacher.objects.create(user=cls.user, name="مدرس")
        cls.support = Course.objects.create(name="Support", semester=1405)
        cls.course = Course.objects.create(name="Camp", semester=1405, support_course=cls.support)
        cls.subject = Olympiad.objects.create(name="Physics")
        cls.other = Olympiad.objects.create(name="Chemistry")

    def rows(self, endpoint, **params):
        response = self.client.get(f"/api/integrations/v1/{endpoint}/", params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["results"]

    def enroll(self, user, subject):
        return Profile.objects.create(
            user=user, course=self.course, olympiad=subject, national_code=user.username,
            first_name="Private", last_name="Student", mobile_number="09120000000",
            parent_mobile_number="09121111111", gmail="private@example.test",
        )

    def series(self, course, subject=None, teacher=None):
        return CourseNotice.objects.create(
            course=course, olympiad=subject, teacher=teacher or self.teacher,
            start_date="2027-01-02", starts_at="12:00", ends_at="13:00",
        )

    def test_students_are_distinct_accounts_without_profile_or_login_fields(self):
        other = User.objects.create_user("۰۰۱۲۳۴۵۶۷۸", is_active=False)
        User.objects.create_user("no-student-record")
        self.enroll(self.user, self.subject)
        self.enroll(self.user, self.other)
        self.enroll(other, self.subject)
        self.assertEqual(self.rows("students"), [
            {"id": student_id(self.user.pk), "is_active": True},
            {"id": student_id(other.pk), "is_active": False},
        ])
        self.assertNotEqual(student_id(self.user.pk), teacher_id(self.user.pk))
        inactive = self.rows("enrollments")[-1]
        self.assertEqual(inactive["student_id"], student_id(other.pk))
        self.assertFalse(inactive["is_active"])
        self.assertEqual(inactive["calendar_scopes"], [])
        self.assertEqual(inactive["material_scopes"], [])

    def test_duplicate_enrollments_collapse_until_last_membership_is_removed(self):
        first = self.enroll(self.user, self.subject)
        second = self.enroll(self.user, self.subject)
        self.enroll(self.user, self.other)
        self.assertEqual(len(self.rows("enrollments")), 2)
        filters = {"olympiad_id": self.subject.pk, "course_id": self.course.pk}
        enrollment, = self.rows("enrollments", **filters)
        student = student_id(self.user.pk)
        self.assertEqual(enrollment, {
            "id": f"{student}:{self.course.pk}:{self.subject.pk}",
            "student_id": student, "course_id": self.course.pk, "olympiad_id": self.subject.pk,
            "is_active": True,
            "calendar_scopes": [{"course_id": self.course.pk, "olympiad_id": self.subject.pk}],
            "material_scopes": [
                {"course_id": course.pk, "olympiad_id": subject}
                for course in (self.course, self.support) for subject in (None, self.subject.pk)
            ],
        })
        self.assertEqual(self.rows("enrollments", course_id=self.support.pk), [])
        first.delete()
        self.assertEqual(self.rows("enrollments", **filters), [enrollment])
        second.delete()
        self.assertEqual(self.rows("enrollments", **filters), [])

    def test_general_enrollment_filter_excludes_subject_rows(self):
        self.enroll(self.user, None)
        self.enroll(self.user, self.subject)
        row, = self.rows("enrollments", olympiad_id="none")
        self.assertIsNone(row["olympiad_id"])
        self.assertEqual(row["id"], f"{student_id(self.user.pk)}:{self.course.pk}:general")

    def test_grants_match_the_portal_for_general_subject_and_linked_classes(self):
        for course in (self.course, self.support):
            for subject in (None, self.subject, self.other):
                self.series(course, subject)
                Session.objects.create(course=course, olympiad=subject, teacher=self.teacher,
                                       number_of_session=1, date="2027-01-02")
        profile = self.enroll(self.user, None)
        for subject, semester in ((None, 1405), (self.subject, 1405), (self.subject, 1406)):
            with self.subTest(subject=subject, support_semester=semester):
                profile.olympiad = subject
                profile.save()
                Course.objects.filter(pk=self.support.pk).update(semester=semester)
                row, = self.rows("enrollments")
                calendar = student_series(self.user).values_list("course_id", "olympiad_id")
                materials = {(item.course_id, item.olympiad_id)
                             for group in material_groups(self.user) for item in group["sessions"]}
                self.assertEqual({(s["course_id"], s["olympiad_id"]) for s in row["calendar_scopes"]}, set(calendar))
                self.assertEqual({(s["course_id"], s["olympiad_id"]) for s in row["material_scopes"]}, materials)

    def test_teachers_group_roles_and_include_substitute_assignments(self):
        role = Teacher.objects.create(user=self.user, name="Alternate", olympiad=self.subject)
        Teacher.objects.create(user=self.user, name="Duplicate", olympiad=self.subject)
        Teacher.objects.create(user=self.user, name="Second", olympiad=self.other)
        colleague = User.objects.create_user("09123333333")
        substitute = Teacher.objects.create(user=colleague, name="Substitute")
        self.series(None)
        first = self.series(self.course)
        self.series(self.course, teacher=role)
        second = self.series(self.support, teacher=role)
        CourseNoticeOverride.objects.create(series=first, date="2027-01-02", teacher=substitute)
        CourseNoticeMove.objects.create(series=second, original_date="2027-01-02", new_date="2027-01-03",
                                        teacher=substitute)
        course = Course.objects.create(name="Past", semester=1404)
        Session.objects.create(course=course, teacher=role, number_of_session=1, date="2026-03-21")
        # Count, page, memberships, and one union of the four assignment sources.
        with self.assertNumQueries(4):
            teachers = self.rows("teachers")
        self.assertEqual(teachers, [
            {"id": teacher_id(self.user.pk), "name": self.teacher.name, "is_active": True,
             "olympiad_ids": [self.subject.pk, self.other.pk],
             "course_ids": [self.support.pk, self.course.pk, course.pk]},
            {"id": teacher_id(colleague.pk), "name": substitute.name, "is_active": True,
             "olympiad_ids": [], "course_ids": [self.support.pk, self.course.pk]},
        ])
        self.assertEqual(self.rows("teachers", page_size=1, page=2), teachers[1:])
