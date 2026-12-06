from dal import autocomplete
from .models import Teacher

class TeacherAutocomplete(autocomplete.Select2QuerySetView):

    def get_queryset(self):

        qs = Teacher.objects.all()

        olympiad_id = self.forwarded.get("olympiad")

        if olympiad_id:
            qs = qs.filter(olympiad_id=olympiad_id)
        # else: show all teachers (no filtering)

        if self.q:
            qs = qs.filter(name__icontains=self.q)

        return qs
