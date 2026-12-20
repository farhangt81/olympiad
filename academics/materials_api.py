from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from .materials import material_groups, missing_local_file


def material_url(field):
    return field.url if field and not missing_local_file(field) else None


def attachment(field, unavailable):
    if field:
        url = material_url(field)
        return {"status": "available" if url else "missing", "url": url}
    return {"status": "unavailable" if unavailable else "pending", "url": None}


def session_details(session):
    return {
        "id": session.pk, "number": session.number_of_session, "title": session.title,
        "date": session.date, "teacher": session.teacher.name, "section": session.section,
        "topic": session.topic, "videoStatus": session.video_status,
        "lectureNote": attachment(session.lecture_note, session.lecture_note_not_exist),
        "practice": attachment(session.practice, session.practice_not_exist),
    }


@method_decorator(never_cache, name="dispatch")
class MaterialsAPI(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        result = []
        for group in material_groups(request.user):
            course, olympiad = group["course"], group["olympiad"]
            result.append({
                "course": {"id": course.pk, "name": course.name, "semester": course.semester},
                "olympiad": {"id": olympiad.pk, "name": olympiad.name} if olympiad else None,
                "sessions": [session_details(s) for s in group["sessions"]],
                "files": [{"id": f.pk, "number": f.number_of_file, "title": f.title,
                           "url": material_url(f.file)} for f in group["important_files"]],
            })
        return Response({"groups": result})
