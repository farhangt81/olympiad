from django.urls import path
from . import views

urlpatterns = [
    path('sessions/', views.CourseSessionList.as_view(), name='sessions'),
]
