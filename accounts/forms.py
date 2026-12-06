from django import forms
from django.contrib.auth.forms import AuthenticationForm

class LoginForm(AuthenticationForm):
    def __init__(self, request = ..., *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields['username'].label = 'نام کاربری'
        self.fields['username'].help_text = 'برای ورود دانش آموزان نام کاربری همان کد ملی هست.'
        self.fields['password'].label = 'رمز عبور'

        self.fields['username'].widget = forms.TextInput(attrs={
            'class': 'form-control'
        })
        self.fields['password'].widget = forms.PasswordInput(attrs={
            'class': 'form-control'
        })

class ExcelUploadForm(forms.Form):
    file = forms.FileField(label="فایل اکسل", widget=forms.ClearableFileInput(attrs={"accept": ".xlsx"}),
                           help_text="ستون‌های الزامی: کد ملی، دوره، سال و المپیاد. المپیاد خالی یعنی عضویت عمومی.")
