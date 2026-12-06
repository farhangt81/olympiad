from django.urls import path
from . import views
from accounts.autocomplete import TeacherAutocomplete

urlpatterns = [
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('teacher-autocomplete/', TeacherAutocomplete.as_view(), name="teacher-autocomplete"),
]
