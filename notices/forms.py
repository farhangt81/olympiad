from dal import autocomplete
from django import forms
from .models import CourseNotice
from django.urls import reverse_lazy

class OccurrenceForm(forms.ModelForm):

    olympiad = forms.IntegerField(widget=forms.HiddenInput())

    class Meta:
        model = CourseNotice
        fields = ["topic", "teacher", "starts_at", "ends_at", "number_of_period", "course_link"]

        widgets = {
            "teacher": autocomplete.ModelSelect2(
                url=reverse_lazy("teacher-autocomplete"),
                forward=["olympiad"],
            )
        }

    def clean(self):
        cleaned = super().clean()

        start = cleaned.get("starts_at")
        end = cleaned.get("ends_at")

        if start and end and end <= start:
            raise forms.ValidationError("زمان پایان باید بعد از زمان شروع باشد.")

        return cleaned
