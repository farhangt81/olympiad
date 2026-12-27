from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from olympiad.digits import ascii_digits, digit_variants

from .models import Profile, Teacher


IDENTIFIER_LENGTHS = {Profile: 10, Teacher: 11}


def matching_username(value, candidates=None):
    """Keep distinct legacy logins separate, even when their digits look alike."""
    variants = digit_variants(value)
    if len(variants) == 1:
        return value
    if candidates is None:
        candidates = set(get_user_model().objects.filter(username__in=variants).values_list("username", flat=True))
    if value in candidates:
        return value
    matches = [name for name in variants if name in candidates]
    if len(matches) > 1:
        raise ValidationError("چند حساب با این شناسه وجود دارد. نام کاربری را دقیقاً مانند حساب وارد کنید.")
    return matches[0] if matches else ascii_digits(value)


def clean_identifier(value, length):
    if not isinstance(value, str) or len(value.strip()) != length or not value.strip().isdecimal():
        raise ValidationError(f"شناسه باید به صورت رشته‌ای با {length} رقم وارد شود.")
    return value.strip()


def new_record_login(model, identifier):
    """Prepare an unsaved login so validation cannot leave an orphaned account."""
    username = clean_identifier(identifier, IDENTIFIER_LENGTHS[model])
    return get_user_model()(username=ascii_digits(username))


def insert_new_logins(accounts):
    """Only insert new logins, in the same transaction as their memberships."""
    if not accounts:
        return
    for user in accounts:
        if user.pk is not None:
            raise ValueError("Cannot initialize an existing login.")
        user.set_password(user.username)
    # A concurrent insert of the same username must abort the membership,
    # never reset the winner's password or create a duplicate membership.
    get_user_model().objects.bulk_create(accounts)


class LoginConflict(Exception):
    message = "هم‌زمان حسابی با این شناسه ثبت شد. لطفاً دوباره تلاش کنید."


def save_record_login(user):
    if user.pk is None:
        try:
            with transaction.atomic():
                insert_new_logins([user])
        except IntegrityError as exc:
            if not get_user_model().objects.filter(username=user.username).exists():
                raise
            raise LoginConflict from exc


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
        try:
            username = matching_username(identifier)
        except ValidationError as exc:
            raise ValidationError({identifier_field: exc.messages}) from exc
        user = users.filter(username=username).first()
        if user is None:
            return new_record_login(model, username)
    duplicates = model.objects.filter(user=user, **scope)
    if instance and instance.pk:
        duplicates = duplicates.exclude(pk=instance.pk)
    if duplicates.exists():
        raise ValidationError({"olympiad": "این عضویت قبلاً برای این حساب ثبت شده است."})
    return user
