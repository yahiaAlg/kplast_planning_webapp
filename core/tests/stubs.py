"""Empty templates so view tests run before the front end exists."""
from django.conf import settings
from django.test import override_settings


def stub_templates(*names):
    options = {**settings.TEMPLATES[0]["OPTIONS"], "loaders": [
        ("django.template.loaders.locmem.Loader", dict.fromkeys(names, "ok"))]}
    return override_settings(TEMPLATES=[{**settings.TEMPLATES[0], "APP_DIRS": False,
                                         "OPTIONS": options}])
