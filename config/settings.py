import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Development defaults. Set these environment variables for a real deployment.
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-key-not-for-production" if DEBUG else "")
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = ["django.contrib.staticfiles", "rest_framework", "trips"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
STATIC_URL = "static/"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# OpenStreetMap's tile server rejects requests without a Referer header, and
# Django's default policy ("same-origin") would remove it.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

FUEL_ROUTE = {
    "MAX_RANGE_MILES": 500,
    "MILES_PER_GALLON": 10,
    # How far from the road a station may be. The wider values are used only when
    # the route cannot be driven with the stations inside the narrower ones.
    "CORRIDOR_MILES": [10, 25, 50],
    # A stop must save at least this many dollars, or it is not worth making.
    "MIN_SAVING_PER_STOP": 5.0,
    "OSRM_URL": "https://router.project-osrm.org",
    "NOMINATIM_URL": "https://nominatim.openstreetmap.org",
    "HTTP_TIMEOUT_SECONDS": 15,
    "CACHE_SECONDS": 24 * 60 * 60,
}
