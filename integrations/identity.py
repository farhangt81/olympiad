"""Stable, role-specific public identities independent of the bearer token."""
import hmac

from django.conf import settings


def _external_id(role, user_id):
    key = bytes.fromhex(settings.EDUCATION_API_ID_KEY)
    message = f"education:v1:{role}:{user_id}".encode("ascii")
    return role + "_" + hmac.digest(key, message, "sha256")[:16].hex()


def student_id(user_id):
    return _external_id("student", user_id)


def teacher_id(user_id):
    return _external_id("teacher", user_id)
