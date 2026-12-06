from django.contrib.admin.views.autocomplete import AutocompleteJsonView
from .models import Teacher


class TeacherAutocompleteByOlympiad(AutocompleteJsonView):

    model_admin = None   # ✅ required so as_view can accept it

    def get_queryset(self):
        qs = Teacher.objects.all()

        olympiad_id = self.request.GET.get("olympiad")

        if olympiad_id:
            qs = qs.filter(olympiad_id=olympiad_id)
        else:
            qs = qs.none()

        return qs
