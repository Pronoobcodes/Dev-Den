from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.template.loader import render_to_string
from django.test import Client, TestCase, override_settings
from django.urls import path


def _boom_view(request):
    raise RuntimeError("boom")


def _forbidden_view(request):
    raise PermissionDenied("nope")


def _bad_request_view(request):
    raise SuspiciousOperation("bad")


urlpatterns = [
    path("boom/", _boom_view),
    path("forbidden/", _forbidden_view),
    path("bad/", _bad_request_view),
]


@override_settings(
    DEBUG=False,
    ALLOWED_HOSTS=["testserver"],
    STORAGES={"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}},
)
class CustomErrorPagesTests(TestCase):
    def test_404_renders_custom_page_without_debug_detail(self):
        resp = self.client.get("/this-route-does-not-exist-xyz/")
        self.assertEqual(resp.status_code, 404)
        body = resp.content.decode("utf-8")
        self.assertIn("Page not found", body)
        self.assertNotIn("URLconf", body)

    @override_settings(ROOT_URLCONF="blogApp.test_error_pages")
    def test_500_renders_standalone_page(self):
        client = Client(raise_request_exception=False)
        resp = client.get("/boom/")
        self.assertEqual(resp.status_code, 500)
        self.assertIn("Something went wrong", resp.content.decode("utf-8"))

    @override_settings(ROOT_URLCONF="blogApp.test_error_pages")
    def test_403_and_400_render_standalone_pages(self):
        self.assertEqual(self.client.get("/forbidden/").status_code, 403)
        self.assertEqual(self.client.get("/bad/").status_code, 400)
        self.assertIn("Access denied", render_to_string("403.html"))
        self.assertIn("Bad request", render_to_string("400.html"))
