from django.apps import AppConfig
from django.core.checks import Tags, register


class OlympiadConfig(AppConfig):
    name = "olympiad"

    def ready(self):
        from .portal_assets import check_collected_portal

        register(Tags.staticfiles, deploy=True)(check_collected_portal)
