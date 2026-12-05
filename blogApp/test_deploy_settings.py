import json
import os
import pathlib
import subprocess
import sys
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from blogApp.models import Category, Post, User


def _eval_settings(env_overrides):
    env = os.environ.copy()
    for k in ("RENDER", "DJANGO_DEBUG", "DJANGO_SECRET_KEY", "RENDER_EXTERNAL_HOSTNAME", "EXTRA_ALLOWED_HOSTS", "EXTRA_CSRF_TRUSTED_ORIGINS"):
        env.pop(k, None)
    env.update(env_overrides)
    code = (
        "import json, os; "
        "os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'blogProject.settings'); "
        "from django.conf import settings; "
        "print(json.dumps({"
        "'DEBUG': settings.DEBUG, "
        "'ALLOWED_HOSTS': settings.ALLOWED_HOSTS, "
        "'CSRF_TRUSTED_ORIGINS': settings.CSRF_TRUSTED_ORIGINS, "
        "'SECURE_PROXY_SSL_HEADER': getattr(settings, 'SECURE_PROXY_SSL_HEADER', None), "
        "'INSTALLED_APPS': list(settings.INSTALLED_APPS), "
        "'MIDDLEWARE': list(settings.MIDDLEWARE)"
        "}))"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


class DeploySettingsSubprocessTests(SimpleTestCase):
    def test_render_defaults_debug_false_and_requires_secret_key(self):
        res = _eval_settings({"RENDER": "true"})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("ImproperlyConfigured", res.stderr)

    def test_render_with_secret_key_sets_debug_false_and_proxy_header(self):
        res = _eval_settings({
            "RENDER": "true",
            "DJANGO_SECRET_KEY": "test-prod-secret-key-value",
            "RENDER_EXTERNAL_HOSTNAME": "my-app.onrender.com",
            "EXTRA_ALLOWED_HOSTS": " example.com , , sub.example.com ",
            "EXTRA_CSRF_TRUSTED_ORIGINS": " https://example.com , ",
        })
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertFalse(data["DEBUG"])
        self.assertIn("my-app.onrender.com", data["ALLOWED_HOSTS"])
        self.assertIn("example.com", data["ALLOWED_HOSTS"])
        self.assertIn("sub.example.com", data["ALLOWED_HOSTS"])
        self.assertNotIn("", data["ALLOWED_HOSTS"])
        self.assertIn("https://my-app.onrender.com", data["CSRF_TRUSTED_ORIGINS"])
        self.assertIn("https://example.com", data["CSRF_TRUSTED_ORIGINS"])
        self.assertEqual(data["SECURE_PROXY_SSL_HEADER"], ["HTTP_X_FORWARDED_PROTO", "https"])
        self.assertNotIn("django_browser_reload", data["INSTALLED_APPS"])

    def test_django_debug_true_overrides_render(self):
        res = _eval_settings({"RENDER": "true", "DJANGO_DEBUG": "True"})
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["DEBUG"])

    def test_build_sh_has_lf_and_required_commands(self):
        raw = pathlib.Path("build.sh").read_bytes()
        self.assertNotIn(b"\r", raw)
        text = raw.decode("utf-8")
        for cmd in (
            "set -o errexit",
            "pip install -r requirements.txt",
            "python manage.py collectstatic --no-input",
            "python manage.py migrate --no-input",
        ):
            self.assertIn(cmd, text)


@override_settings(STORAGES={"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class HealthzAndFallbackTests(TestCase):
    def test_healthz_returns_ok_with_zero_queries(self):
        with self.assertNumQueries(0):
            resp = self.client.get(reverse("healthz"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, b"ok")

    def test_missing_avatar_and_post_image_render_fallbacks(self):
        user = User.objects.create_user(email="u@example.com", username="u1", password="Password123!")
        cat = Category.objects.create(name="Tech", color="blue", icon="code-2")
        post = Post.objects.create(title="No Image", description="Body", category=cat, created_by=user)
        resp = self.client.get(reverse("post", args=[post.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("avatar.svg", resp.content.decode("utf-8"))
