from django import forms
from django.contrib.auth.forms import AuthenticationForm

class LoginForm(AuthenticationForm):
    def __init__(self, request = ..., *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields['username'].label = 'نام کاربری'
        self.fields['username'].help_text = 'برای ورود دانش آموزان نام کاربری همان کد ملی هست.'
        self.fields['password'].label = 'رمز عبور'
        self.fields['password'].help_text = 'برای ورود دانش آموزان رمز عبور همان کد ملی هست.'

        self.fields['username'].widget = forms.TextInput(attrs={
            'class': 'form-control'
        })
        self.fields['password'].widget = forms.PasswordInput(attrs={
            'class': 'form-control'
        })

class ExcelUploadForm(forms.Form):
    file = forms.FileField(label="فایل اکسل", help_text="اکسل باید این ستون ها را داشته باشد: نام٬ نام خانوادگی٬ المپیاد٬ دوره٬ پایه‌٬ رشته تحصیلی‌٬ جنسیت٬ کد ملی٬ شماره موبایل٬ موبایل اولیا٬ استان٬ شهر٬ نام مدرسه٬ نوع مدرسه٬ سال٬ جیمیل.")
