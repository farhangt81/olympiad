from django.urls import path
from olympiad.content_pages import content_page
from .views import classic_materials

urlpatterns = [
    path('sessions/classic/', classic_materials, name='classic_sessions'),
    path('sessions/', content_page('materials', classic_materials, 'classic_sessions',
                                   switch='REACT_COURSE_MATERIALS_ENABLED'), name='sessions'),
]
