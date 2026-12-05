from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from django.templatetags.static import static
from django.urls import reverse

from blogApp.forms import ProfileSettingsForm, RegistrationForm
from blogApp.models import Category, Message, Post


User = get_user_model()
TEST_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


def make_png():
    from io import BytesIO

    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (4, 4), "blue").save(buffer, format="PNG")
    return SimpleUploadedFile("avatar.png", buffer.getvalue(), content_type="image/png")


class RegistrationFormTests(TestCase):
    def registration_data(self, **overrides):
        data = {
            "fullname": "Example Writer",
            "username": "example_writer",
            "email": "WRITER@example.test",
            "password1": "Z!4kL9xQp2rT",
            "password2": "Z!4kL9xQp2rT",
        }
        data.update(overrides)
        return data

    def test_registration_normalizes_email_and_accepts_valid_username(self):
        form = RegistrationForm(data=self.registration_data())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["email"], "writer@example.test")
        self.assertEqual(form.cleaned_data["username"], "example_writer")

    def test_registration_rejects_non_ascii_username_characters(self):
        form = RegistrationForm(data=self.registration_data(username="writer-🙂"))
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_registration_rejects_case_insensitive_username_collision(self):
        User.objects.create_user(
            email="existing@example.test",
            username="Example_Writer",
        )
        form = RegistrationForm(data=self.registration_data(username="example_writer"))
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_registration_rejects_case_insensitive_email_collision(self):
        User.objects.create_user(
            email="writer@example.test",
            username="existing_writer",
        )
        form = RegistrationForm(data=self.registration_data())
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)


@override_settings(STORAGES=TEST_STORAGES)
class AuthViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="MixedCase@example.test",
            username="existing_user",
            fullname="Existing User",
            password="Z!4kL9xQp2rT",
        )

    def test_login_authenticates_case_insensitive_email(self):
        response = self.client.post(
            reverse("login"),
            {"email": "mixedcase@EXAMPLE.test", "password": "Z!4kL9xQp2rT"},
        )
        self.assertRedirects(response, reverse("home"))
        self.assertIn("_auth_user_id", self.client.session)

    def test_login_shows_error_for_invalid_credentials(self):
        response = self.client.post(
            reverse("login"),
            {"email": self.user.email, "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid email or password.")

    def test_inactive_user_cannot_log_in(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        response = self.client.post(
            reverse("login"),
            {"email": self.user.email, "password": "Z!4kL9xQp2rT"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_register_creates_account_and_logs_user_in(self):
        response = self.client.post(
            reverse("register"),
            {
                "fullname": "New Member",
                "username": "new_member",
                "email": "NEW@EXAMPLE.TEST",
                "password1": "Z!4kL9xQp2rT",
                "password2": "Z!4kL9xQp2rT",
            },
        )
        self.assertRedirects(response, reverse("home"))
        created = User.objects.get(username="new_member")
        self.assertEqual(created.email, "new@example.test")
        self.assertTrue(created.check_password("Z!4kL9xQp2rT"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), created.pk)

    def test_logout_requires_post_and_clears_session(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 302)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_username_status_reports_taken_and_invalid_names(self):
        taken = self.client.get(reverse("check-username"), {"username": "EXISTING_USER"})
        invalid = self.client.get(reverse("check-username"), {"username": "bad<name>"})
        self.assertContains(taken, "already taken")
        self.assertContains(invalid, "ASCII letters")
        self.assertNotContains(invalid, "<script>")

    def test_authenticated_user_can_check_their_own_username(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("check-username"),
            {"username": self.user.username},
        )
        self.assertContains(response, "is available")


@override_settings(STORAGES=TEST_STORAGES)
class ProfileViewsTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.test",
            username="profile_owner",
            fullname="Profile Owner",
            bio="A real profile.",
        )
        self.viewer = User.objects.create_user(
            email="viewer@example.test",
            username="profile_viewer",
            fullname="Profile Viewer",
        )
        self.category = Category.objects.create(name="Engineering", color="blue")
        self.post = Post.objects.create(
            title="A real profile post",
            description="Useful notes for the community.",
            created_by=self.owner,
            category=self.category,
        )
        self.comment = Message.objects.create(
            user=self.owner,
            post=self.post,
            body="<script>alert('x')</script>",
        )

    def test_missing_avatar_file_uses_static_fallback(self):
        self.owner.avatar.name = "images/avatar.svg"
        self.owner.save(update_fields=["avatar"])

        self.assertEqual(self.owner.avatar_url, static("media/images/avatar.svg"))

    def test_profile_does_not_shadow_authenticated_user_context(self):
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("profile", args=[self.owner.pk]))
        self.assertEqual(response.context["profile_user"], self.owner)
        self.assertEqual(response.context["user"], self.viewer)
        self.assertContains(response, "A real profile post")
        comments = self.client.get(
            reverse("profile", args=[self.owner.pk]),
            {"tab": "comments"},
        )
        self.assertContains(comments, "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;")

    def test_private_profile_tabs_are_hidden_from_other_visitors(self):
        response = self.client.get(reverse("profile", args=[self.owner.pk]))
        self.assertNotContains(response, 'data-tab="upvoted"')
        self.assertNotContains(response, 'data-tab="bookmarks"')

    def test_owner_can_view_upvoted_and_bookmarked_posts(self):
        other_post = Post.objects.create(
            title="Saved for later",
            description="A bookmarked post.",
            created_by=self.viewer,
            category=self.category,
        )
        self.post.upvotes.add(self.owner)
        other_post.bookmarks.add(self.owner)
        self.client.force_login(self.owner)

        upvoted = self.client.get(
            reverse("profile", args=[self.owner.pk]),
            {"tab": "upvoted"},
        )
        bookmarked = self.client.get(
            reverse("profile", args=[self.owner.pk]),
            {"tab": "bookmarks"},
        )
        self.assertContains(upvoted, "A real profile post")
        self.assertContains(bookmarked, "Saved for later")

    def test_profile_htmx_tab_response_is_a_partial(self):
        response = self.client.get(
            reverse("profile", args=[self.owner.pk]),
            {"tab": "comments"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Commented on")
        self.assertNotContains(response, "<!doctype html>")

    def test_profile_posts_are_paginated_server_side(self):
        for index in range(9):
            Post.objects.create(
                title=f"Paged post {index}",
                description="Pagination test post.",
                created_by=self.owner,
            )
        response = self.client.get(
            reverse("profile", args=[self.owner.pk]),
            {"tab": "posts", "page": 2},
        )
        self.assertEqual(response.context["tab_page"].number, 2)
        self.assertContains(response, "Page 2 of 2")
        self.assertEqual(response.content.decode().count("post-card glass"), 2)

    def test_profile_activity_and_heatmap_use_saved_posts_and_comments(self):
        response = self.client.get(
            reverse("profile", args=[self.owner.pk]),
            {"tab": "activity"},
        )
        self.assertContains(response, "A real profile post")
        self.assertContains(response, "Last 12 weeks")
        self.assertEqual(len(response.context["heatmap"]), 84)
        self.assertEqual(sum(cell["count"] for cell in response.context["heatmap"]), 2)

    def test_profile_website_rejects_unsafe_scheme(self):
        self.owner.website = "javascript:alert(1)"
        self.owner.save(update_fields=["website"])
        response = self.client.get(reverse("profile", args=[self.owner.pk]))
        self.assertNotContains(response, "javascript:")


@override_settings(STORAGES=TEST_STORAGES)
class UpdateUserViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="settings@example.test",
            username="settings_user",
            fullname="Settings User",
            password="Z!4kL9xQp2rT",
        )

    def test_settings_requires_login(self):
        response = self.client.get(reverse("update-user"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('update-user')}",
        )

    def test_profile_section_saves_without_changing_email(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("update-user"),
            {
                "form_type": "profile",
                "fullname": "Updated Name",
                "username": "updated_user",
                "bio": "A short bio",
                "location": "Toronto",
                "website": "https://example.test",
            },
        )
        self.assertRedirects(response, reverse("update-user"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.fullname, "Updated Name")
        self.assertEqual(self.user.username, "updated_user")
        self.assertEqual(self.user.email, "settings@example.test")

    def test_email_section_normalizes_and_saves_email(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("update-user"),
            {"form_type": "account", "email": "UPDATED@EXAMPLE.TEST"},
        )
        self.assertRedirects(response, reverse("update-user"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "updated@example.test")

    def test_email_section_rejects_case_insensitive_collision(self):
        User.objects.create_user(
            email="taken@example.test",
            username="taken_user",
        )
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("update-user"),
            {"form_type": "account", "email": "TAKEN@EXAMPLE.TEST"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")

    def test_password_change_keeps_the_session_authenticated(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("update-user"),
            {
                "form_type": "password",
                "old_password": "Z!4kL9xQp2rT",
                "new_password1": "Y!9uP4aQ2sXk",
                "new_password2": "Y!9uP4aQ2sXk",
            },
        )
        self.assertRedirects(response, reverse("update-user"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Y!9uP4aQ2sXk"))
        self.assertEqual(self.client.get(reverse("update-user")).status_code, 200)

    def test_removing_avatar_resets_to_default_without_deleting_static_asset(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            previous_avatar = Path(media_root) / "images" / "previous-avatar.png"
            previous_avatar.parent.mkdir()
            previous_avatar.write_bytes(b"old avatar")
            self.user.avatar.name = "images/previous-avatar.png"
            self.user.save(update_fields=["avatar"])
            form = ProfileSettingsForm(
                data={
                    "fullname": self.user.fullname,
                    "username": self.user.username,
                    "bio": self.user.bio or "",
                    "location": self.user.location,
                    "website": self.user.website,
                    "remove_avatar": "on",
                },
                instance=self.user,
            )
            self.assertTrue(form.is_valid(), form.errors)
            with self.captureOnCommitCallbacks(execute=True):
                form.save()
            self.user.refresh_from_db()
            self.assertEqual(self.user.avatar.name, "static/media/images/avatar.svg")
            self.assertFalse(previous_avatar.exists())
            avatar_asset = Path(__file__).resolve().parent.parent / "static" / "media" / "images" / "avatar.svg"
            self.assertTrue(avatar_asset.is_file())

    def test_avatar_storage_rejects_paths_outside_media_root(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            with self.assertRaises(SuspiciousFileOperation):
                default_storage.path("../outside-avatar.png")

    def test_avatar_upload_rejects_non_image_data(self):
        form = ProfileSettingsForm(
            data={
                "fullname": self.user.fullname,
                "username": self.user.username,
                "bio": "",
                "location": "",
                "website": "",
            },
            files={"avatar": SimpleUploadedFile("avatar.png", b"not an image", content_type="image/png")},
            instance=self.user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("avatar", form.errors)

    def test_avatar_upload_is_stored_under_media_root(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            form = ProfileSettingsForm(
                data={
                    "fullname": self.user.fullname,
                    "username": self.user.username,
                    "bio": "",
                    "location": "",
                    "website": "",
                },
                files={"avatar": make_png()},
                instance=self.user,
            )
            self.assertTrue(form.is_valid(), form.errors)
            user = form.save()
            stored_path = Path(media_root) / user.avatar.name
            self.assertTrue(stored_path.is_file())

    def test_profile_settings_reject_case_insensitive_username_collision(self):
        User.objects.create_user(
            email="another@example.test",
            username="Other_User",
        )
        form = ProfileSettingsForm(
            data={
                "fullname": self.user.fullname,
                "username": "other_user",
                "bio": "",
                "location": "",
                "website": "",
            },
            instance=self.user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)
