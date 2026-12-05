import re
from django.test import TestCase, override_settings
from django.urls import reverse
from blogApp.models import Category, Message, Post, User
from chat.models import PrivateMessage


@override_settings(STORAGES={"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class SiteCrawlAndCleanupQATest(TestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(
            email="alice@example.com", username="alice", password="Password123!"
        )
        self.user2 = User.objects.create_user(
            email="bob@example.com", username="bob", password="Password123!"
        )
        self.categories = []
        for idx, (color, _label) in enumerate(Category.COLOR_CHOICES):
            self.categories.append(
                Category.objects.create(
                    name=f"Cat{idx}",
                    description=f"Desc {idx}",
                    color=color,
                    icon="code-2",
                )
            )
        self.post = Post.objects.create(
            title="Crawl Post",
            description="Hello **world**",
            category=self.categories[0],
            created_by=self.user1,
        )
        self.post.upvotes.add(self.user2)
        self.post.bookmarks.add(self.user1)
        self.comment = Message.objects.create(
            user=self.user1, post=self.post, body="Nice post"
        )
        PrivateMessage.objects.create(
            sender=self.user1, recipient=self.user2, body="Hi Bob"
        )

    def _assert_clean_html(self, response, url):
        self.assertNotIn(response.status_code, (404, 500), f"{url} returned {response.status_code}")
        if response.status_code == 200 and "text/html" in response.get("Content-Type", ""):
            html = response.content.decode("utf-8", errors="replace")
            for bad in ("{{", "{%", "Traceback", "<!-- DJANGO:", "<!-- PARTIAL:", "unsplash.com", "style.css", "script.js", "private_chat.js", "\\icons\\"):
                self.assertNotIn(bad, html, f"Found {bad!r} in {url}")

    def test_crawl_anonymous_and_authenticated(self):
        urls = [
            reverse("home"),
            reverse("home") + "?q=Crawl&sort=top&time=week",
            reverse("categories"),
            reverse("activity-page"),
            reverse("post", args=[self.post.pk]),
            reverse("profile", args=[self.user1.pk]) + "?tab=posts",
            reverse("login"),
            reverse("register"),
            reverse("inbox"),
            reverse("private-messages", args=[self.user2.username]),
            reverse("update-user"),
            reverse("create-post"),
            reverse("update-post", args=[self.post.pk]),
        ]
        for client_logged_in in (False, True):
            if client_logged_in:
                self.client.force_login(self.user1)
            else:
                self.client.logout()
            seen = set()
            for url in urls:
                resp = self.client.get(url)
                self._assert_clean_html(resp, url)
                if resp.status_code == 200:
                    html = resp.content.decode("utf-8", errors="replace")
                    for href in re.findall(r'<a\b[^>]*\bhref="(/[^"]*)"', html):
                        if any(skip in href for skip in ("logout", "delete-", "upvote-", "downvote-", "toggle-bookmark")):
                            continue
                        if href not in seen:
                            seen.add(href)
                            sub = self.client.get(href)
                            self._assert_clean_html(sub, href)

    def test_get_fallbacks_do_not_mutate_state(self):
        self.client.force_login(self.user1)
        # Vote / bookmark GETs redirect without mutating
        for name in ("upvote-post", "downvote-post", "toggle-bookmark"):
            resp = self.client.get(reverse(name, args=[self.post.pk]))
            self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.post.upvotes.count(), 1)
        self.assertEqual(self.post.downvotes.count(), 0)
        self.assertEqual(self.post.bookmarks.count(), 1)

        # Delete GETs redirect without deleting
        resp_post = self.client.get(reverse("delete-post", args=[self.post.pk]))
        self.assertEqual(resp_post.status_code, 302)
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())

        resp_msg = self.client.get(reverse("delete-message", args=[self.comment.pk]))
        self.assertEqual(resp_msg.status_code, 302)
        self.assertTrue(Message.objects.filter(pk=self.comment.pk).exists())

        # Logout GET redirects to home without logging out
        resp_logout = self.client.get(reverse("logout"))
        self.assertEqual(resp_logout.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)
