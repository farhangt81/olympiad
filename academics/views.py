from django.shortcuts import render
from django.views.generic.list import ListView
from academics.models import Session, ImportantFile
from accounts.models import Profile
from django.db.models import Q
from collections import defaultdict
from academics.models import Course
from django.contrib.auth.mixins import LoginRequiredMixin

# Create your views here.
class CourseSessionList(LoginRequiredMixin, ListView):
    model = Session
    template_name = "academics/sessions_list.html"
    context_object_name = "files"
    login_url = '/account/login/'
    ordering = ["-date"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        camp = Course.objects.get(name="کمپ طلاگیری")
        debuging_camp = Course.objects.get(name="رفع اشکال کمپ طلاگیری")

        # user courses/olympiads
        query = Q()
        for p in Profile.objects.filter(user=self.request.user).select_related("course", "olympiad"):
            if p.course == camp:
                query |= Q(course=debuging_camp, olympiad=p.olympiad) | Q(course=debuging_camp, olympiad__isnull=True)
            query |= Q(course=p.course, olympiad=p.olympiad) | Q(course=p.course, olympiad__isnull=True)

        sessions = Session.objects.filter(query).select_related("course").order_by("number_of_session")
        important_files = ImportantFile.objects.filter(query).select_related("course").order_by("number_of_file")

        course_files = defaultdict(lambda: {
            "important_files": [],
            "sessions": []
        })

        for f in important_files:
            key = f"{f.course.name} {f.olympiad} {f.course.semester}" if f.olympiad else f"{f.course}"
            course_files[key]["important_files"].append(f)

        for s in sessions:
            key = f"{s.course.name} {s.olympiad} {s.course.semester}" if s.olympiad else f"{s.course}"
            course_files[key]["sessions"].append(s)

        context["course_files"] = dict(course_files)

        return context
