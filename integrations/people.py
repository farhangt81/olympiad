"""Education directory and grants. Profile and Teacher rows are memberships."""
from collections import defaultdict

from rest_framework import serializers

from academics.models import Session
from accounts.models import Profile, Teacher
from notices.models import CourseNotice, CourseNoticeMove, CourseNoticeOverride
from .base import IntegrationListView, filter_catalog
from .identity import student_id, teacher_id


def accounts_for(model):
    return model.objects.values("user_id", "user__is_active").order_by("user_id").distinct()


def assigned_courses(user_ids):
    """All recorded associations, including historic and substitute assignments."""
    def pairs(model, field):
        return model.objects.filter(teacher__user_id__in=user_ids).order_by().values_list("teacher__user_id", field)

    return pairs(Session, "course_id").union(
        pairs(CourseNotice, "course_id"),
        pairs(CourseNoticeOverride, "series__course_id"),
        pairs(CourseNoticeMove, "series__course_id"),
    )


class TeacherPage(serializers.ListSerializer):
    def to_representation(self, data):
        # Resolve all memberships and assignments in two queries per page.
        ids = [row["user_id"] for row in data]
        names, subjects, courses = {}, defaultdict(set), defaultdict(list)
        memberships = Teacher.objects.filter(user_id__in=ids).order_by("pk")
        for user_id, name, subject_id in memberships.values_list("user_id", "name", "olympiad_id"):
            names.setdefault(user_id, name)
            if subject_id is not None:
                subjects[user_id].add(subject_id)
        for user_id, course_id in assigned_courses(ids):
            if course_id is not None:
                courses[user_id].append(course_id)
        return super().to_representation([
            {
                "id": teacher_id(uid), "name": names[uid], "is_active": row["user__is_active"],
                "olympiad_ids": sorted(subjects[uid]), "course_ids": sorted(courses[uid]),
            }
            for row in data if (uid := row["user_id"]) in names
        ])


class TeacherSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    is_active = serializers.BooleanField()
    olympiad_ids = serializers.ListField(child=serializers.IntegerField())
    course_ids = serializers.ListField(child=serializers.IntegerField())

    class Meta:
        list_serializer_class = TeacherPage


class TeacherList(IntegrationListView):
    serializer_class = TeacherSerializer

    def get_queryset(self):
        return accounts_for(Teacher)


class StudentSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    is_active = serializers.BooleanField(source="user__is_active")

    def get_id(self, row):
        return student_id(row["user_id"])


class StudentList(IntegrationListView):
    serializer_class = StudentSerializer

    def get_queryset(self):
        return accounts_for(Profile)


class EnrollmentSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    student_id = serializers.SerializerMethodField()
    course_id = serializers.IntegerField()
    olympiad_id = serializers.IntegerField(allow_null=True)
    is_active = serializers.BooleanField(source="user__is_active")
    calendar_scopes = serializers.SerializerMethodField()
    material_scopes = serializers.SerializerMethodField()

    def get_student_id(self, row):
        return student_id(row["user_id"])

    def get_id(self, row):
        subject = row["olympiad_id"] if row["olympiad_id"] is not None else "general"
        return f'{self.get_student_id(row)}:{row["course_id"]}:{subject}'

    def get_calendar_scopes(self, row):
        # Match notices.calendar.student_series, including general-to-general only.
        if not row["user__is_active"]:
            return []
        return [{"course_id": row["course_id"], "olympiad_id": row["olympiad_id"]}]

    def get_material_scopes(self, row):
        # Match academics.materials.material_groups. A null subject is never a wildcard.
        if not row["user__is_active"]:
            return []
        courses = [row["course_id"]]
        support = row["course__support_course_id"]
        if (support is not None and support != row["course_id"]
                and row["course__semester"] == row["course__support_course__semester"]):
            courses.append(support)
        subjects = [None] if row["olympiad_id"] is None else [None, row["olympiad_id"]]
        return [{"course_id": course, "olympiad_id": subject} for course in courses for subject in subjects]


class EnrollmentList(IntegrationListView):
    serializer_class = EnrollmentSerializer
    allowed_filters = ("course_id", "olympiad_id")

    def get_queryset(self):
        profiles = filter_catalog(Profile.objects.all(), self.request.query_params)
        # Exclude profile PKs and personal data so identical memberships collapse in SQL.
        return profiles.values(
            "user_id", "user__is_active", "course_id", "olympiad_id", "course__semester",
            "course__support_course_id", "course__support_course__semester",
        ).order_by("user_id", "course_id", "olympiad_id").distinct()
