from django.contrib import admin

# Register your models here.
class UserTrackedAdminMixin:
    def stamp_user(self, obj, user, creating: bool = False):
        # Safe even if obj doesn't have these fields
        if hasattr(obj, "updated_by_id"):
            obj.updated_by = user

        if creating and hasattr(obj, "created_by_id") and not obj.created_by_id:
            obj.created_by = user

    def save_model(self, request, obj, form, change):
        user = request.user
        if user:
            if not change and not obj.created_by_id:
                obj.created_by = user
            obj.updated_by = user
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        user = request.user

        for obj in instances:
            if user:
                if not obj.pk and not getattr(obj, "created_by_id", None):
                    obj.created_by = user
                if hasattr(obj, "updated_by"):
                    obj.updated_by = user
            obj.save()

        formset.save_m2m()
