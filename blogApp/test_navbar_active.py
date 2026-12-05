from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase, override_settings
from django.urls import resolve, reverse

from .models import Post
from .templatetags.blog_extras import category_vars


User = get_user_model()


class ActiveNavigationParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = {"desktop": [], "mobile": []}
        self.all_current = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attributes = dict(attrs)
        if attributes.get("aria-current") == "page":
            self.all_current.append(attributes.get("data-nav-name"))
        group = attributes.get("data-nav-group")
        if group in self.current and attributes.get("aria-current") == "page":
            self.current[group].append(attributes.get("data-nav-name"))


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class NavbarActiveStateTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="nav-owner@example.com", username="nav-owner", password="pass"
        )
        self.other = User.objects.create_user(
            email="nav-other@example.com", username="nav-other", password="pass"
        )

    def assert_active_links(self, url, expected, user=None):
        request = RequestFactory().get(url)
        request.resolver_match = resolve(url)
        request.user = user or AnonymousUser()
        markup = render_to_string("blogApp/partials/navbar.html", request=request)
        parser = ActiveNavigationParser()
        parser.feed(markup)
        for group in ("desktop", "mobile"):
            self.assertEqual(parser.current[group], [expected], group)
        self.assertEqual(parser.all_current, [expected, expected])

    def test_navbar_active_link_for_each_destination(self):
        self.assert_active_links(reverse("home"), "Home")
        self.assert_active_links(reverse("categories"), "Categories")
        self.assert_active_links(reverse("activity-page"), "Activity")

        self.client.force_login(self.owner)
        self.assert_active_links(reverse("inbox"), "Messages", self.owner)
        self.assert_active_links(
            reverse("private-messages", kwargs={"username": self.other.username}),
            "Messages",
            self.owner,
        )

    def test_unmapped_pages_have_no_active_nav_link(self):
        post = Post.objects.create(title="Not a nav page", created_by=self.owner)
        urls = [
            reverse("post", args=[post.pk]),
            reverse("send-private-message", kwargs={"username": self.other.username}),
        ]
        for url in urls:
            with self.subTest(url=url):
                request = RequestFactory().get(url)
                request.resolver_match = resolve(url)
                request.user = AnonymousUser()
                markup = render_to_string("blogApp/partials/navbar.html", request=request)
                parser = ActiveNavigationParser()
                parser.feed(markup)
                self.assertEqual(parser.current, {"desktop": [], "mobile": []})
                self.assertEqual(parser.all_current, [])

    def test_category_color_variables_cover_all_palette_values(self):
        expected = {
            "blue": ("#60a5fa", "rgba(96,165,250,.12)"),
            "violet": ("#a78bfa", "rgba(167,139,250,.12)"),
            "emerald": ("#34d399", "rgba(52,211,153,.11)"),
            "amber": ("#fbbf24", "rgba(251,191,36,.11)"),
            "rose": ("#fb7185", "rgba(251,113,133,.11)"),
            "cyan": ("#22d3ee", "rgba(34,211,238,.11)"),
            "pink": ("#f472b6", "rgba(244,114,182,.11)"),
            "orange": ("#fb923c", "rgba(251,146,60,.11)"),
            "teal": ("#2dd4bf", "rgba(45,212,191,.11)"),
            "lime": ("#a3e635", "rgba(163,230,53,.10)"),
        }
        self.assertEqual(
            {color: (category_vars(color)["hex"], category_vars(color)["glow"]) for color in expected},
            expected,
        )
