from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from blogApp.models import Category, Message, Post


User = get_user_model()


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
)
class PostDetailTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.com",
            username="owner",
            password="pass",
        )
        self.reader = User.objects.create_user(
            email="reader@example.com",
            username="reader",
            password="pass",
        )
        self.category = Category.objects.create(name="Engineering", color="blue")
        self.post = Post.objects.create(
            title="A thoughtful post",
            description="## A real heading\n\nA **safe** paragraph.",
            created_by=self.owner,
            category=self.category,
        )

    def test_detail_renders_real_content_and_increments_views_once(self):
        response = self.client.get(reverse("post", args=[self.post.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "blogApp/pages/post_detail.html")
        self.assertContains(response, 'x-data="postDetail()"', html=False)
        self.assertContains(response, "window.postDetail = function()", html=False)
        self.assertContains(response, '<h2 id="a-real-heading">A real heading</h2>', html=False)
        self.assertContains(response, "On this page")
        self.assertNotContains(response, "unsplash.com")
        self.post.refresh_from_db()
        self.assertEqual(self.post.views, 1)

    def test_boosted_detail_counts_as_a_view_but_comment_page_does_not(self):
        self.client.get(
            reverse("post", args=[self.post.pk]),
            HTTP_HX_REQUEST="true",
            HTTP_HX_BOOSTED="true",
        )
        self.client.get(
            reverse("post", args=[self.post.pk]),
            {"page": 1},
            HTTP_HX_REQUEST="true",
        )

        self.post.refresh_from_db()
        self.assertEqual(self.post.views, 1)

    def test_comment_requires_authentication_and_valid_body(self):
        anonymous = self.client.post(
            reverse("post", args=[self.post.pk]),
            {"body": "Hello"},
            HTTP_HX_REQUEST="true",
        )
        self.assertIn("HX-Redirect", anonymous.headers)

        self.client.login(email="reader@example.com", password="pass")
        invalid = self.client.post(reverse("post", args=[self.post.pk]), {"body": "   "})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(Message.objects.count(), 0)

        valid = self.client.post(
            reverse("post", args=[self.post.pk]),
            {"body": "A helpful response"},
        )
        self.assertRedirects(valid, reverse("post", args=[self.post.pk]))
        comment = Message.objects.get()
        self.assertEqual(comment.body, "A helpful response")
        self.assertTrue(self.post.participants.filter(pk=self.reader.pk).exists())

    def test_htmx_comment_create_and_delete_return_detail_partials(self):
        self.client.login(email="reader@example.com", password="pass")
        response = self.client.post(
            reverse("post", args=[self.post.pk]),
            {"body": "A helpful response"},
            HTTP_HX_REQUEST="true",
        )

        self.assertTemplateUsed(response, "blogApp/partials/post_detail_comment_response.html")
        comment = Message.objects.get()
        self.assertContains(response, "A helpful response")
        deleted = self.client.post(
            reverse("delete-message", args=[comment.pk]),
            HTTP_HX_REQUEST="true",
        )
        self.assertContains(deleted, 'id="post-comment-count-discussion"', html=False)
        self.assertIn("HX-Trigger", deleted.headers)
        self.assertFalse(Message.objects.filter(pk=comment.pk).exists())

    def test_non_htmx_comment_delete_returns_to_post(self):
        comment = Message.objects.create(user=self.reader, post=self.post, body="A response")
        self.client.login(email="reader@example.com", password="pass")

        response = self.client.post(reverse("delete-message", args=[comment.pk]))

        self.assertRedirects(response, reverse("post", args=[self.post.pk]))
        self.assertFalse(Message.objects.filter(pk=comment.pk).exists())

    def test_comment_pages_are_rendered_as_htmx_partials(self):
        for index in range(13):
            Message.objects.create(user=self.reader, post=self.post, body=f"Comment {index}")

        response = self.client.get(
            reverse("post", args=[self.post.pk]),
            {"page": 2, "sort": "newest"},
            HTTP_HX_REQUEST="true",
        )

        self.assertTemplateUsed(response, "blogApp/partials/post_detail_comment_page.html")
        self.assertContains(response, "Load more comments")
