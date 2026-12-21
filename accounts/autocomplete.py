from dal import autocomplete
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from olympiad.digits import digit_variants

from .models import Teacher


def teacher_choices(olympiad=None, search=None):
    rows = Teacher.objects.order_by("name", "pk")
    if olympiad:
        rows = rows.filter(olympiad_id=olympiad)
    if search:
        matches = Q()
        for variant in digit_variants(search):
            matches |= Q(name__icontains=variant)
        rows = rows.filter(matches)
    return rows


class TeacherAutocomplete(autocomplete.Select2QuerySetView):
    def get_queryset(self):
        # Both the classic session editor and the scheduling editor use this widget.
        user = self.request.user
        if not user.is_staff or not any(
            user.has_perm(f"{app}.{action}_{model}")
            for app, model in (("academics", "session"), ("notices", "coursenotice"), ("accounts", "teacher"))
            for action in ("view", "add", "change")
        ):
            raise PermissionDenied
        return teacher_choices(self.forwarded.get("olympiad"), self.q)
