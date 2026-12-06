from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError


def clean_identifier(value, length):
    if not isinstance(value, str) or len(value.strip()) != length or not value.strip().isdecimal():
        raise ValidationError(f"شناسه باید به صورت رشته‌ای با {length} رقم وارد شود.")
    return value.strip()


def resolve_membership(model, instance, identifier_field, identifier, scope):
    """Call inside the record write transaction, after field validation."""
    if instance and instance.pk and all(
        getattr(instance, key + "_id") == getattr(value, "pk", None) for key, value in scope.items()
    ):
        return instance.user
    users = get_user_model().objects.select_for_update()
    if instance and instance.pk:
        user = users.get(pk=instance.user_id)
    else:
        user = users.filter(username=identifier).first()
        if user is None:
            raise ValidationError({identifier_field: "حساب کاربری با این شناسه ثبت نشده است."})
    duplicates = model.objects.filter(user=user, **scope)
    if instance and instance.pk:
        duplicates = duplicates.exclude(pk=instance.pk)
    if duplicates.exists():
        raise ValidationError({"olympiad": "این عضویت قبلاً برای این حساب ثبت شده است."})
    return user
