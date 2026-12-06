from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.cache import never_cache

from .materials import material_groups


@never_cache
@login_required(login_url="login")
def classic_materials(request):
    return render(request, "academics/sessions_list.html", {"course_files": material_groups(request.user)})
