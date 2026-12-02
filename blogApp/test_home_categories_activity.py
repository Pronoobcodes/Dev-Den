from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from chat.models import PrivateMessage
from .models import Category, Message, Post


User = get_user_model()


@override_settings(STORAGES={"default":{"BACKEND":"django.core.files.storage.FileSystemStorage"},"staticfiles":{"BACKEND":"django.contrib.staticfiles.storage.StaticFilesStorage"}})
class MigrationPagesTest(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", username="owner", password="pass")
        self.other = User.objects.create_user(email="other@example.com", username="other", password="pass")
        self.category = Category.objects.create(name="Engineering", description="Build things", color="blue")
        self.post = Post.objects.create(title="A real post", description="Useful body", created_by=self.owner, category=self.category)

    def test_home_normal_partial_boosted_and_pagination(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "blogApp/pages/home.html")
        htmx = self.client.get(reverse("home"), HTTP_HX_REQUEST="true")
        self.assertEqual(htmx.status_code, 200)
        self.assertTemplateUsed(htmx, "blogApp/partials/post_feed.html")
        boosted = self.client.get(reverse("home"), HTTP_HX_REQUEST="true", HTTP_HX_BOOSTED="true")
        self.assertTemplateUsed(boosted, "blogApp/pages/home.html")

    def test_home_filters_and_safe_fallbacks(self):
        for params in (
            {"q":"real"}, {"category":str(self.category.pk)}, {"sort":"top"},
            {"sort":"discussed"}, {"sort":"trending"}, {"time":"today"},
            {"author":"owner"}, {"sort":"invalid","time":"invalid","category":"invalid"},
        ):
            response = self.client.get(reverse("home"), params)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "A real post")

    def test_votes_toggle_switch_and_delete_and_bookmark(self):
        self.client.login(email="owner@example.com", password="pass")
        up = self.client.post(reverse("upvote-post", args=[self.post.pk]), HTTP_HX_REQUEST="true")
        self.assertContains(up, "vote-box")
        self.assertTrue(self.post.upvotes.filter(pk=self.owner.pk).exists())
        down = self.client.post(reverse("downvote-post", args=[self.post.pk]), HTTP_HX_REQUEST="true")
        self.assertFalse(self.post.upvotes.filter(pk=self.owner.pk).exists())
        self.assertTrue(self.post.downvotes.filter(pk=self.owner.pk).exists())
        bookmark = self.client.post(reverse("toggle-bookmark", args=[self.post.pk]), HTTP_HX_REQUEST="true")
        self.assertIn("HX-Trigger", bookmark.headers)
        self.assertTrue(self.post.bookmarks.filter(pk=self.owner.pk).exists())
        deleted = self.client.post(reverse("delete-post", args=[self.post.pk]))
        self.assertRedirects(deleted, reverse("home"))

    def test_anonymous_actions_redirect_for_htmx(self):
        up = self.client.post(reverse("upvote-post", args=[self.post.pk]), HTTP_HX_REQUEST="true")
        self.assertIn("HX-Redirect", up.headers)
        bookmark = self.client.post(reverse("toggle-bookmark", args=[self.post.pk]), HTTP_HX_REQUEST="true")
        self.assertIn("HX-Redirect", bookmark.headers)

    def test_search_suggest_escape_and_min_length(self):
        short = self.client.get(reverse("search-suggest"), {"q":"a"})
        self.assertContains(short, "Quick actions")
        result = self.client.get(reverse("search-suggest"), {"q":"real"})
        self.assertContains(result, "A real post")
        self.assertContains(result, 'data-search-item')

    def test_categories_grid_selected_and_counts(self):
        response = self.client.get(reverse("categories"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Engineering")
        selected = self.client.get(reverse("categories"), {"selected":self.category.pk}, HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(selected, "blogApp/partials/category_posts.html")
        self.assertContains(selected, "A real post")

    def test_activity_sources_and_private_message_exclusion(self):
        comment = Message.objects.create(user=self.owner, post=self.post, body="A comment")
        private = PrivateMessage.objects.create(sender=self.owner, recipient=self.other, body="PRIVATE SECRET")
        response = self.client.get(reverse("activity-page"))
        self.assertContains(response, "A real post")
        self.assertContains(response, "A comment")
        self.assertNotContains(response, "PRIVATE SECRET")
        members = self.client.get(reverse("activity-page"), {"type":"members"})
        self.assertContains(members, "owner")
        anonymous_mine = self.client.get(reverse("activity-page"), {"scope":"mine"})
        self.assertContains(anonymous_mine, "Sign in")

    def test_activity_poll_and_htmx_page(self):
        response = self.client.get(reverse("activity-page"), HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(response, "blogApp/partials/activity_list.html")
        no_new = self.client.get(reverse("activity-page"), {"since":"2999-01-01T00:00:00Z"})
        self.assertEqual(no_new.status_code, 204)
        page_two = self.client.get(reverse("activity-page"), {"page":2}, HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(page_two, "blogApp/partials/activity_items_page.html")

    def test_xss_is_escaped_in_home_search_and_activity(self):
        bad = '<script>alert("x")</script>'
        self.post.title = bad
        self.post.description = bad
        self.post.save()
        self.owner.username = "x<script>"
        self.owner.save()
        response = self.client.get(reverse("home"))
        self.assertContains(response, "&lt;script&gt;", html=False)
        self.assertNotContains(response, "<script>alert")
        suggest = self.client.get(reverse("search-suggest"), {"q":"script"})
        self.assertContains(suggest, "&lt;script&gt;", html=False)

    def test_marker_scan(self):
        import glob
        for path in glob.glob("blogApp/templates/blogApp/pages/*.html") + glob.glob("blogApp/templates/blogApp/partials/*.html"):
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn("<!-- DJANGO:", text)
            self.assertNotIn("<!-- PARTIAL:", text)
