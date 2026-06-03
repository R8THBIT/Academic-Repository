from django.apps import AppConfig


class RepositoryConfig(AppConfig):
    name = 'repository'

    def ready(self):
        from . import signals  # noqa: F401

