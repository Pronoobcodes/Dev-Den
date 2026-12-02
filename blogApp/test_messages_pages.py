import json

from django.test import TestCase, override_settings
from django.urls import reverse

from blogApp.models import User
from chat.models import PrivateMessage


TEST_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


@override_settings(STORAGES=TEST_STORAGES)
class MessagingPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="current@example.test",
            username="current_user",
            fullname="Current User",
            password="test-password",
        )
        self.other = User.objects.create_user(
            email="other@example.test",
            username="other_user",
            fullname="Other User",
        )
        self.client.force_login(self.user)

    def test_inbox_and_thread_render_the_shared_messages_page(self):
        inbox = self.client.get(reverse("inbox"))
        thread = self.client.get(
            reverse("private-messages", args=[self.other.username])
        )

        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(thread.status_code, 200)
        self.assertContains(inbox, 'id="messages-shell"')
        self.assertContains(thread, "Say hello to start the conversation.")
        self.assertContains(thread, 'id="chat-config"')
        self.assertContains(thread, f"/ws/pm/{self.other.username}/")

    def test_thread_htmx_response_marks_incoming_messages_read_and_returns_oob(self):
        message = PrivateMessage.objects.create(
            sender=self.other,
            recipient=self.user,
            body="A new message",
        )

        response = self.client.get(
            reverse("private-messages", args=[self.other.username]),
            HTTP_HX_REQUEST="true",
        )

        message.refresh_from_db()
        self.assertTrue(message.read)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<!doctype html>")
        self.assertContains(response, "New messages")
        self.assertContains(response, 'hx-swap-oob="innerHTML"')
        self.assertContains(response, 'id="nav-unread-desktop"')

    def test_before_query_returns_only_the_older_message_page(self):
        older = PrivateMessage.objects.create(
            sender=self.other,
            recipient=self.user,
            body="Older history",
            read=True,
        )
        newer = PrivateMessage.objects.create(
            sender=self.user,
            recipient=self.other,
            body="Current history",
        )

        response = self.client.get(
            reverse("private-messages", args=[self.other.username]),
            {"before": newer.pk},
            HTTP_HX_REQUEST="true",
        )

        self.assertContains(response, "Older history")
        self.assertNotContains(response, "Current history")
        self.assertEqual(response.context["thread"]["messages"][0].pk, older.pk)

    def test_unread_marker_survives_loading_history_older_than_the_first_page(self):
        messages = []
        for index in range(53):
            incoming = index % 2 == 0
            messages.append(PrivateMessage.objects.create(
                sender=self.other if incoming else self.user,
                recipient=self.user if incoming else self.other,
                body=f"History {index}",
                read=index != 0,
            ))

        initial = self.client.get(
            reverse("private-messages", args=[self.other.username]),
            HTTP_HX_REQUEST="true",
        )
        self.assertContains(initial, f"unread_marker={messages[0].pk}")

        older_page = self.client.get(
            reverse("private-messages", args=[self.other.username]),
            {
                "before": messages[3].pk,
                "unread_marker": messages[0].pk,
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertContains(older_page, "New messages")
        self.assertContains(older_page, "History 0")

    def test_people_search_excludes_self_and_inactive_accounts(self):
        inactive = User.objects.create_user(
            email="inactive@example.test",
            username="inactive_user",
            fullname="Inactive User",
            is_active=False,
        )

        response = self.client.get(
            reverse("people-search"),
            {"q": "user"},
            HTTP_HX_REQUEST="true",
        )

        self.assertContains(response, self.other.username)
        self.assertNotContains(response, self.user.username)
        self.assertNotContains(response, inactive.username)
        self.assertNotContains(response, "<!doctype html>")

    def test_send_json_preserves_the_legacy_response_shape(self):
        response = self.client.post(
            reverse("send-private-message", args=[self.other.username]),
            {"body": "Hello from JSON"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        data = json.loads(response.content)
        self.assertEqual(
            set(data),
            {"ok", "id", "body", "sender", "created"},
        )
        self.assertTrue(data["ok"])
        self.assertEqual(data["body"], "Hello from JSON")
        self.assertEqual(data["sender"], self.user.username)

    def test_htmx_send_returns_a_message_partial_and_rejects_oversized_body(self):
        endpoint = reverse("send-private-message", args=[self.other.username])
        response = self.client.post(
            endpoint,
            {"body": "Hello from HTMX"},
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<!doctype html>")
        self.assertContains(response, "Hello from HTMX")
        self.assertTrue(
            PrivateMessage.objects.filter(
                sender=self.user,
                recipient=self.other,
                body="Hello from HTMX",
            ).exists()
        )

        invalid = self.client.post(
            endpoint,
            {"body": "x" * 2001},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertContains(invalid, "1-2000 characters", status_code=400)
