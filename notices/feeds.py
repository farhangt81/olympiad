from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef, Q

from accounts.models import Profile
from .models import Notice, TeacherNotice


FEED_PAGE_SIZE = 20


def require_feed_role(user, teacher):
    if teacher:
        if not user.teacher.exists():
            raise PermissionDenied
    elif not user.is_staff and user.teacher.exists() and not user.profile.exists():
        raise PermissionDenied


def visible_notices(user, teacher=False):
    require_feed_role(user, teacher)
    if teacher:
        subjects = user.teacher.exclude(olympiad_id=None).values("olympiad_id")
        no_recipient = Q(user_mobile_number__isnull=True) | Q(user_mobile_number="")
        queryset = TeacherNotice.objects.filter(
            Q(show_to_all=True) | Q(user_mobile_number=user.username) | (no_recipient & Q(olympiad_id__in=subjects))
        )
    else:
        profiles = Profile.objects.filter(user=user)
        course_only = Q(olympiad__isnull=True, course_id__in=profiles.values("course_id"))
        subject_only = Q(course__isnull=True, olympiad_id__in=profiles.values("olympiad_id"))
        enrolled_pair = Exists(profiles.filter(course_id=OuterRef("course_id"), olympiad_id=OuterRef("olympiad_id")))
        no_recipient = Q(user_national_code__isnull=True) | Q(user_national_code="")
        queryset = Notice.objects.filter(
            Q(show_to_all=True) | Q(user_national_code=user.username)
            | (no_recipient & (course_only | subject_only | enrolled_pair))
        )
    return queryset.order_by("-created_at", "-pk")
