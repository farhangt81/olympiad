from django.conf import settings
from django.db.models import Exists, OuterRef, Q

from accounts.models import Profile
from .models import ImportantFile, Session


def missing_local_file(field):
    # A database-only restore can include paths absent from the preview volume.
    return bool(field and getattr(settings, "CHECK_LOCAL_MATERIAL_FILES", False)
                and not field.storage.exists(field.name))


def _visible_materials(user):
    # Staff can read every class's materials. Editing uses separate model permissions.
    if user.is_staff:
        return Q()

    enrollments = Profile.objects.filter(user=user).filter(
        Q(course_id=OuterRef("course_id"))
        | Q(course__support_course_id=OuterRef("course_id"), course__semester=OuterRef("course__semester"))
    )
    return (
        (Q(olympiad__isnull=True) & Exists(enrollments))
        | Exists(enrollments.filter(olympiad_id=OuterRef("olympiad_id")))
    )


def material_groups(user):
    visible = _visible_materials(user)
    groups = {}
    files = ImportantFile.objects.filter(visible).select_related("course", "olympiad").order_by("number_of_file", "pk")
    sessions = Session.objects.filter(visible).select_related("course", "olympiad", "teacher").order_by("number_of_session", "pk")
    for kind, records in [("important_files", files), ("sessions", sessions)]:
        for record in records:
            key = (record.course_id, record.olympiad_id)
            if key not in groups:
                groups[key] = {"course": record.course, "olympiad": record.olympiad, "important_files": [], "sessions": []}
            groups[key][kind].append(record)
    return sorted(groups.values(), key=lambda g: (-g["course"].semester, g["course"].name, g["course"].pk,
                                                  g["olympiad"].pk if g["olympiad"] else 0))
