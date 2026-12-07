from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer

from .feeds import FEED_PAGE_SIZE, visible_notices


class FeedItem(serializers.Serializer):
    id = serializers.IntegerField()
    text = serializers.CharField()
    link = serializers.CharField(allow_null=True)
    createdAt = serializers.DateTimeField(source="created_at")


class FeedPagination(PageNumberPagination):
    page_size = FEED_PAGE_SIZE


@method_decorator(never_cache, name="dispatch")
class NoticeFeedAPI(ListAPIView):
    teacher = False
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]
    serializer_class = FeedItem
    pagination_class = FeedPagination

    def get_queryset(self):
        return visible_notices(self.request.user, self.teacher)
