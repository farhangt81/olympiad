import hashlib
import re
import secrets

from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed, NotFound, PermissionDenied, ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.throttling import SimpleRateThrottle


class EducationClient:
    """Service principal with no Django user, session or staff permissions."""
    is_authenticated = True
    is_staff = False


class EducationAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return 'Bearer realm="education"'

    def authenticate(self, request):
        digest = settings.EDUCATION_API_TOKEN_SHA256
        key = settings.EDUCATION_API_ID_KEY
        if not all(re.fullmatch(r"[a-f0-9]{64}", s) for s in (digest, key)) or digest == key:
            raise NotFound()
        if not request.is_secure():
            raise PermissionDenied("HTTPS required.")
        parts = get_authorization_header(request).split()
        if (len(parts) != 2 or parts[0].lower() != b"bearer" or len(parts[1]) < 32
                or not secrets.compare_digest(hashlib.sha256(parts[1]).hexdigest(), digest)):
            raise AuthenticationFailed("Valid education API token required.")
        return EducationClient(), None


class EducationThrottle(SimpleRateThrottle):
    rate = "60/min"

    def get_cache_key(self, request, view):
        # One integration client across all nine routes. Never cache the credential.
        return "education:v1:requests"


class EducationPagination(PageNumberPagination):
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 200


def positive_integer(params, key, maximum=2**63 - 1):
    raw = params[key]
    if not re.fullmatch(r"[1-9][0-9]{0,18}", raw) or int(raw) > maximum:
        raise ValidationError({key: f"Expected a positive integer up to {maximum}."})
    return int(raw)


def filter_catalog(rows, params):
    if "course_id" in params:
        rows = rows.filter(course_id=positive_integer(params, "course_id"))
    if "olympiad_id" in params:
        subject = None if params["olympiad_id"] == "none" else positive_integer(params, "olympiad_id")
        rows = rows.filter(olympiad_id=subject)
    return rows


@method_decorator(never_cache, name="dispatch")
class IntegrationListView(ListAPIView):
    authentication_classes = [EducationAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = [EducationThrottle]
    renderer_classes = [JSONRenderer]
    parser_classes = []
    http_method_names = ["get"]
    pagination_class = EducationPagination
    allowed_filters = ()

    def list(self, request, *args, **kwargs):
        params = request.query_params
        for name, values in params.lists():
            if name not in ("page", "page_size", *self.allowed_filters) or len(values) != 1:
                raise ValidationError("Unsupported or repeated query parameter.")
        if "page" in params:
            positive_integer(params, "page")
        if "page_size" in params:
            positive_integer(params, "page_size", self.pagination_class.max_page_size)
        return super().list(request, *args, **kwargs)
