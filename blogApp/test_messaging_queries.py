from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from chat.models import PrivateMessage
from blogApp.messaging import (
    conversation_list,
    message_payloads,
    private_room_name,
    thread_context,
)
from blogApp.models import User


TEST_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


@override_settings(STORAGES=TEST_STORAGES)
class MessagingQueryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="current@example.test",
            username="current_user",
            fullname="Current User",
        )
        self.other = User.objects.create_user(
            email="other@example.test",
            username="other_user",
            fullname="Other User",
        )
        self.third = User.objects.create_user(
            email="third@example.test",
            username="third_user",
            fullname="Third User",
        )

    def test_conversation_list_has_unread_counts_and_bounded_queries(self):
        old_message = PrivateMessage.objects.create(
            sender=self.other,
            recipient=self.user,
            body="Earlier",
            read=True,
        )
        latest_message = PrivateMessage.objects.create(
            sender=self.user,
            recipient=self.other,
            body="Latest",
        )
        unread_message = PrivateMessage.objects.create(
            sender=self.third,
            recipient=self.user,
            body="Unread",
        )
        PrivateMessage.objects.filter(pk=old_message.pk).update(
            created=timezone.now() - timedelta(days=1)
        )
        PrivateMessage.objects.filter(pk=unread_message.pk).update(
            created=timezone.now() - timedelta(hours=1)
        )

        with self.assertNumQueries(3):
            conversations = conversation_list(self.user)

        self.assertEqual([item["other"] for item in conversations], [self.other, self.third])
        self.assertTrue(conversations[0]["last_from_me"])
        self.assertFalse(conversations[1]["last_from_me"])
        self.assertEqual(conversations[1]["unread_count"], 1)
        self.assertEqual(conversations[0]["last_message"], latest_message)
        self.assertEqual(
            [item["other"] for item in conversation_list(
                self.user, q="OTHER", unread_only=True
            )],
            [],
        )
        self.assertEqual(
            [item["other"] for item in conversation_list(
                self.user, q="third", unread_only=True
            )],
            [self.third],
        )

    def test_thread_context_returns_chronological_newest_page_and_unread_marker(self):
        created_messages = []
        for index in range(53):
            sender = self.other if index % 2 == 0 else self.user
            message = PrivateMessage.objects.create(
                sender=sender,
                recipient=self.user if sender == self.other else self.other,
                body=f"Message {index}",
                read=index != 4,
            )
            created_messages.append(message)

        thread = thread_context(self.user, self.other)

        self.assertTrue(thread["has_more"])
        self.assertEqual(len(thread["messages"]), 50)
        self.assertEqual(
            [message.pk for message in thread["messages"]],
            [message.pk for message in created_messages[3:]],
        )
        self.assertEqual(thread["first_unread_id"], created_messages[4].pk)
        self.assertEqual(thread["oldest_message_id"], created_messages[3].pk)
        older_page = thread_context(
            self.user,
            self.other,
            before=created_messages[10].pk,
        )
        self.assertEqual(
            [message.pk for message in older_page["messages"]],
            [message.pk for message in created_messages[:10]],
        )

    def test_payload_and_room_helpers_share_the_websocket_contract(self):
        message = PrivateMessage.objects.create(
            sender=self.user,
            recipient=self.other,
            body="<b>Hello</b>\n there",
        )

        event, notification = message_payloads(message)

        self.assertEqual(private_room_name(self.user.pk, self.other.pk),
                         private_room_name(self.other.pk, self.user.pk))
        self.assertEqual(event["body"], message.body)
        self.assertEqual(event["sender_id"], self.user.pk)
        self.assertEqual(notification["type"], "message")
        self.assertEqual(notification["sender"], self.user.username)
        self.assertEqual(notification["sender_name"], self.user.display_name)
        self.assertEqual(notification["preview"], "Hello there")
        self.assertEqual(notification["thread_url"], f"/messages/{self.user.username}/")
