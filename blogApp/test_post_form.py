from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from blogApp.forms import PostForm
from blogApp.models import Category, Post


User = get_user_model()


def image_upload(name="cover.png", image_format="PNG", padding=b""):
    buffer = BytesIO()
    Image.new("RGB", (2, 2), color="red").save(buffer, format=image_format)
    return SimpleUploadedFile(
        name,
        buffer.getvalue() + padding,
        content_type=f"image/{image_format.lower()}",
    )


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
)
class PostFormTests(TestCase):
    def setUp(self):
        self.media_dir = TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.owner = User.objects.create_user(
            email="owner@example.com",
            username="owner",
            password="pass",
        )
        self.other = User.objects.create_user(
            email="other@example.com",
            username="other",
            password="pass",
        )

    def post_data(self, **overrides):
        data = {
            "title": "A useful post",
            "description": "A thoughtful body.",
            "category": "Engineering",
        }
        data.update(overrides)
        return data

    def test_create_normalizes_category_and_preserves_existing_metadata(self):
        existing = Category.objects.create(
            name="Engineering",
            description="Keep this description",
            icon="code",
            color="violet",
        )
        self.client.login(email="owner@example.com", password="pass")

        response = self.client.post(
            reverse("create-post"),
            self.post_data(category="  eNGINEERING  "),
        )

        post = Post.objects.get()
        existing.refresh_from_db()
        self.assertRedirects(response, reverse("post", args=[post.pk]))
        self.assertEqual(post.category_id, existing.pk)
        self.assertEqual(existing.description, "Keep this description")
        self.assertEqual(existing.icon, "code")
        self.assertEqual(existing.color, "violet")

    def test_new_category_whitespace_is_normalized_and_title_is_limited(self):
        form = PostForm(self.post_data(category="  New   Topic "))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["category"], "New Topic")

        too_long = PostForm(self.post_data(title="x" * 121))
        self.assertFalse(too_long.is_valid())
        self.assertIn("title", too_long.errors)

    def test_image_validation_enforces_size_and_supported_formats(self):
        oversized = image_upload(padding=b"x" * (8 * 1024 * 1024))
        oversized_form = PostForm(self.post_data(), files={"image": oversized})
        self.assertFalse(oversized_form.is_valid())
        self.assertIn("image", oversized_form.errors)

        unsupported = image_upload("cover.bmp", image_format="BMP")
        unsupported_form = PostForm(self.post_data(), files={"image": unsupported})
        self.assertFalse(unsupported_form.is_valid())
        self.assertIn("image", unsupported_form.errors)

    def test_create_persists_uploaded_image_and_redirects_to_detail(self):
        self.client.login(email="owner@example.com", password="pass")

        response = self.client.post(
            reverse("create-post"),
            {**self.post_data(), "image": image_upload()},
        )

        post = Post.objects.get()
        self.assertRedirects(response, reverse("post", args=[post.pk]))
        self.assertTrue(post.image.name.startswith("images/"))

    def test_edit_is_owner_only_and_redirects_to_detail(self):
        category = Category.objects.create(name="Engineering", color="teal")
        post = Post.objects.create(
            title="Before",
            description="Original body",
            category=category,
            created_by=self.owner,
        )
        self.client.login(email="other@example.com", password="pass")
        denied = self.client.get(reverse("update-post", args=[post.pk]))
        self.assertEqual(denied.status_code, 403)

        self.client.login(email="owner@example.com", password="pass")
        response = self.client.post(
            reverse("update-post", args=[post.pk]),
            self.post_data(title="After", category=" engineering "),
        )

        post.refresh_from_db()
        self.assertRedirects(response, reverse("post", args=[post.pk]))
        self.assertEqual(post.title, "After")
        self.assertEqual(post.category_id, category.pk)
        self.assertEqual(category.color, "teal")

    def test_edit_retains_or_clears_existing_image(self):
        category = Category.objects.create(name="Engineering")
        post = Post.objects.create(
            title="Before",
            description="Original body",
            category=category,
            created_by=self.owner,
            image=image_upload(),
        )
        original_image = post.image.name
        self.client.login(email="owner@example.com", password="pass")

        response = self.client.post(
            reverse("update-post", args=[post.pk]),
            self.post_data(),
        )
        post.refresh_from_db()
        self.assertRedirects(response, reverse("post", args=[post.pk]))
        self.assertEqual(post.image.name, original_image)

        response = self.client.post(
            reverse("update-post", args=[post.pk]),
            {**self.post_data(), "image-clear": "on"},
        )
        post.refresh_from_db()
        self.assertRedirects(response, reverse("post", args=[post.pk]))
        self.assertFalse(post.image)

    def test_preview_uses_server_rendered_sanitized_markdown(self):
        self.client.login(email="owner@example.com", password="pass")

        response = self.client.post(
            reverse("post-preview"),
            {
                "title": "Preview title",
                "description": '<script>alert("x")</script>\n\n**formatted**',
                "category": "Engineering",
            },
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "blogApp/partials/post_form_preview.html")
        self.assertContains(response, "Preview title")
        self.assertContains(response, "<strong>formatted</strong>", html=False)
        self.assertNotContains(response, "<script>alert")

    def test_preview_requires_authentication(self):
        response = self.client.post(
            reverse("post-preview"),
            {"description": "Preview content"},
        )

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('post-preview')}",
        )
