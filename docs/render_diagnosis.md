# Render Startup Diagnosis

Generated: 2026-12-05
Branch: `deploy-fix`

## 1. Root Cause (Ranked #1)
**`blogProject/asgi.py` imports `chat.routing` before `DJANGO_SETTINGS_MODULE` is configured.**
- In `blogProject/asgi.py:16`, `from chat import routing` runs before line 19 (`os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'blogProject.settings')`) and line 20 (`get_asgi_application()`).
- Locally, `manage.py runserver` sets `DJANGO_SETTINGS_MODULE` before Daphne loads `blogProject.asgi`.
- On Render, `daphne -b 0.0.0.0 -p $PORT blogProject.asgi:application` is invoked directly without `DJANGO_SETTINGS_MODULE` set, causing `chat.routing` -> `chat.consumers` -> Django model/auth imports to raise `ImproperlyConfigured` at import time and exit with status 1.

## 2. Settings & Environment Audit
- `DJANGO_SECRET_KEY`: `os.environ.get('DJANGO_SECRET_KEY', 'dev-secret-key')` (does not raise when missing, but insecure in production).
- `DJANGO_DEBUG`: `os.environ.get('DJANGO_DEBUG', 'True') == 'True'` (defaults to `True` even when `RENDER=true`!).
- `ALLOWED_HOSTS`: `['127.0.0.1', 'localhost', '.onrender.com']` (missing `RENDER_EXTERNAL_HOSTNAME` and `EXTRA_ALLOWED_HOSTS`).
- `CSRF_TRUSTED_ORIGINS`: `["https://*.onrender.com"]` (missing `RENDER_EXTERNAL_HOSTNAME` and `EXTRA_CSRF_TRUSTED_ORIGINS`).
- `SECURE_PROXY_SSL_HEADER`: `('HTTP_X_FORWARDED_PROTO', 'https')` (always set, should be gated on `RENDER` or proxy).
- `CSRF_COOKIE_SECURE` / `SESSION_COOKIE_SECURE`: `not DEBUG`.
- `django_browser_reload`: not in `INSTALLED_APPS` or `MIDDLEWARE`.
- `chat/routing.py` & `blogProject/asgi.py`: `from chat import routing` must be moved after `django_asgi_app = get_asgi_application()` and `django.setup()`.
