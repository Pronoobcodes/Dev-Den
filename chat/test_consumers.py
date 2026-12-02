from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser
from django.test import TransactionTestCase, override_settings

from blogApp.models import User
from chat.consumers import PrivateChatConsumer
from chat.models import PrivateMessage
from chat.routing import websocket_urlpatterns


TEST_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


@override_settings(STORAGES=TEST_STORAGES)
class PrivateChatConsumerTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.sender = User.objects.create_user(
            email="sender@example.test",
            username="sender",
            fullname="Sender",
        )
        self.recipient = User.objects.create_user(
            email="recipient@example.test",
            username="recipient",
            fullname="Recipient",
        )

    def communicator(self, user, path):
        communicator = WebsocketCommunicator(URLRouter(websocket_urlpatterns), path)
        communicator.scope["user"] = user
        return communicator

    def test_message_notification_and_read_events_share_the_persisted_contract(self):
        async_to_sync(self._exercise_message_and_read_events)()

    async def _exercise_message_and_read_events(self):
        sender = self.communicator(
            self.sender,
            f"/ws/pm/{self.recipient.username}/",
        )
        recipient = self.communicator(
            self.recipient,
            f"/ws/pm/{self.sender.username}/",
        )
        notifications = self.communicator(
            self.recipient,
            "/ws/notifications/",
        )
        connected_sender, _ = await sender.connect()
        connected_recipient, _ = await recipient.connect()
        connected_notifications, _ = await notifications.connect()
        self.assertTrue(connected_sender)
        self.assertTrue(connected_recipient)
        self.assertTrue(connected_notifications)

        try:
            await sender.send_json_to({
                "type": "message",
                "message": "<b>Hello</b> there",
                "client_id": "client-message-1",
            })
            sender_event = await sender.receive_json_from()
            recipient_event = await recipient.receive_json_from()
            notification = await notifications.receive_json_from()

            self.assertEqual(sender_event["type"], "message")
            self.assertEqual(sender_event["client_id"], "client-message-1")
            self.assertEqual(sender_event["body"], "<b>Hello</b> there")
            self.assertEqual(recipient_event["sender_id"], self.sender.pk)
            self.assertNotIn("client_id", recipient_event)
            self.assertEqual(notification["type"], "message")
            self.assertEqual(notification["preview"], "Hello there")
            self.assertEqual(notification["sender_name"], "Sender")
            self.assertEqual(notification["sender_id"], self.sender.pk)

            await recipient.send_json_to({"type": "read"})
            read_event = await sender.receive_json_from()
            self.assertEqual(read_event["type"], "read")
            self.assertEqual(read_event["reader_id"], self.recipient.pk)
            self.assertEqual(read_event["up_to"], sender_event["id"])
            is_read = await database_sync_to_async(
                lambda: PrivateMessage.objects.get(pk=sender_event["id"]).read
            )()
            self.assertTrue(is_read)
        finally:
            await sender.disconnect()
            await recipient.disconnect()
            await notifications.disconnect()

    def test_invalid_connections_are_rejected(self):
        inactive = User.objects.create_user(
            email="inactive@example.test",
            username="inactive",
            is_active=False,
        )

        async_to_sync(self._assert_rejected)(
            AnonymousUser(),
            self.recipient.username,
            PrivateChatConsumer.CLOSE_ANONYMOUS,
        )
        async_to_sync(self._assert_rejected)(
            self.sender,
            "unknown_user",
            PrivateChatConsumer.CLOSE_UNKNOWN_USER,
        )
        async_to_sync(self._assert_rejected)(
            self.sender,
            inactive.username,
            PrivateChatConsumer.CLOSE_INACTIVE_USER,
        )
        async_to_sync(self._assert_rejected)(
            self.sender,
            self.sender.username,
            PrivateChatConsumer.CLOSE_SELF_CHAT,
        )

    async def _assert_rejected(self, user, username, expected_code):
        communicator = self.communicator(
            user,
            f"/ws/pm/{username}/",
        )
        connected, close_code = await communicator.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, expected_code)

    def test_invalid_frames_return_errors_without_persisting_messages(self):
        async_to_sync(self._exercise_invalid_frames)()

    async def _exercise_invalid_frames(self):
        communicator = self.communicator(
            self.sender,
            f"/ws/pm/{self.recipient.username}/",
        )
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        try:
            await communicator.send_to(text_data="{")
            malformed = await communicator.receive_json_from()
            await communicator.send_json_to({"message": "   "})
            empty = await communicator.receive_json_from()
            await communicator.send_json_to({"message": "x" * 2001})
            too_long = await communicator.receive_json_from()

            self.assertEqual(malformed["code"], "bad_request")
            self.assertEqual(empty["code"], "empty")
            self.assertEqual(too_long["code"], "too_long")
            count = await database_sync_to_async(PrivateMessage.objects.count)()
            self.assertEqual(count, 0)
        finally:
            await communicator.disconnect()

    @override_settings(ALLOWED_HOSTS=["testserver"])
    def test_asgi_rejects_untrusted_websocket_origins(self):
        async def connect_from_untrusted_origin():
            from blogProject.asgi import application

            communicator = WebsocketCommunicator(
                application,
                "/ws/notifications/",
                headers=[
                    (b"host", b"testserver"),
                    (b"origin", b"https://untrusted.example"),
                ],
            )
            return await communicator.connect()

        connected, close_code = async_to_sync(connect_from_untrusted_origin)()
        self.assertFalse(connected)
        self.assertEqual(close_code, 1000)
