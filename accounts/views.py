from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.contrib.auth.views import LoginView, LogoutView
from .forms import LoginForm
from .models import Teacher

# Create your views here.
def landing(request):
    if request.user.is_authenticated:
        if Teacher.objects.filter(user=request.user).exists():
            return redirect('teacher_notice')
        else:
            return redirect('notice')
    return redirect('login')

class LoginView(LoginView):
    form_class = LoginForm
    template_name = 'accounts/login.html'
    next_page = reverse_lazy('home')
    redirect_authenticated_user = True

class LogoutView(LogoutView):
    next_page = reverse_lazy('home')
