import json
import logging
import re
import time
from urllib.parse import urlsplit

from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from django.db.models import Max
from django.urls import reverse
from django.utils.html import strip_tags
from chat.models import PrivateMessage


logger = logging.getLogger(__name__)
from django.contrib.auth import get_user_model




# class ChatConsumer(AsyncWebsocketConsumer):
#     async def connect(self):
#         self.room_name = self.scope['url_route']['kwargs']['room_name']
#         self.room_group_name = f'chat_{self.room_name}'

#         # Join room group
#         await self.channel_layer.group_add(
#             self.room_group_name,
#             self.channel_name
#         )

#         await self.accept()

#     async def disconnect(self, close_code):
#         # Leave room group
#         await self.channel_layer.group_discard(
#             self.room_group_name,
#             self.channel_name
#         )

#     # Receive message from WebSocket
#     async def receive(self, text_data):
#         data = json.loads(text_data)
#         message = data.get('message', '')
#         username = data.get('username', 'Anonymous')

#         # Send message to room group
#         await self.channel_layer.group_send(
#             self.room_group_name,
#             {
#                 'type': 'chat_message',
#                 'message': message,
#                 'username': username,
#             }
#         )

#     # Receive message from room group
#     async def chat_message(self, event):
#         message = event['message']
#         username = event['username']

#         # Send message to WebSocket
#         await self.send(text_data=json.dumps({
#             'message': message,
#             'username': username,
#         }))


class PrivateChatConsumer(AsyncWebsocketConsumer):
    CLOSE_ANONYMOUS = 4401
    CLOSE_UNKNOWN_USER = 4404
    CLOSE_INACTIVE_USER = 4403
    CLOSE_SELF_CHAT = 4400

    async def connect(self):
        user = self.scope["user"]
        if not user.is_authenticated:
            await self.close(code=self.CLOSE_ANONYMOUS)
            return

        self.user_id = user.pk
        self.username = user.get_username()
        self.other_username = self.scope["url_route"]["kwargs"]["username"]
        other = await self._resolve_user(self.other_username)
        if other is None:
            await self.close(code=self.CLOSE_UNKNOWN_USER)
            return
        if not other["is_active"]:
            await self.close(code=self.CLOSE_INACTIVE_USER)
            return
        if other["id"] == self.user_id:
            await self.close(code=self.CLOSE_SELF_CHAT)
            return

        self.other_user_id = other["id"]
        lower_id, higher_id = sorted((self.user_id, self.other_user_id))
        self.room_group_name = f"pm_{lower_id}_{higher_id}"
        self._joined_room = False
        self._rate_limit_tokens = 10.0
        self._rate_limit_updated_at = time.monotonic()

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name,
        )
        self._joined_room = True
        await self.accept()

    async def disconnect(self, close_code):
        if getattr(self, "_joined_room", False):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name,
            )

    async def receive(self, text_data=None, bytes_data=None):
        try:
            data = json.loads(text_data) if text_data is not None else None
        except (json.JSONDecodeError, TypeError):
            await self._send_error("bad_request", "Send a valid JSON object.")
            return
        if not isinstance(data, dict):
            await self._send_error("bad_request", "Send a valid JSON object.")
            return

        frame_type = data.get("type")
        if frame_type == "read":
            await self._mark_read()
            return
        if frame_type not in (None, "message"):
            await self._send_error(
                "bad_request",
                "Unsupported message type.",
                data.get("client_id"),
            )
            return

        client_id = data.get("client_id")
        if client_id is not None and (
            not isinstance(client_id, str) or len(client_id) > 64
        ):
            await self._send_error(
                "bad_request",
                "Invalid client message ID.",
            )
            return
        body = data.get("message")
        if not isinstance(body, str):
            await self._send_error(
                "bad_request",
                "Message text is required.",
                client_id,
            )
            return
        body = body.strip()
        if not body:
            await self._send_error(
                "empty",
                "Message cannot be empty.",
                client_id,
            )
            return
        if len(body) > 2000:
            await self._send_error(
                "too_long",
                "Message cannot exceed 2000 characters.",
                client_id,
            )
            return
        if not self._consume_rate_limit():
            await self._send_error(
                "rate_limited",
                "Please wait before sending another message.",
                client_id,
            )
            return

        try:
            message, notification = await self._save_message(body)
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "private_message",
                    **message,
                    "_origin_channel": self.channel_name,
                    "_client_id": client_id,
                },
            )
            await self.channel_layer.group_send(
                f"user_{self.other_user_id}",
                {
                    "type": "message_notification",
                    "payload": notification,
                },
            )
        except Exception:
            logger.exception(
                "Failed to process a private message from user %s",
                self.user_id,
            )
            await self._send_error(
                "server_error",
                "Unable to send this message right now.",
                client_id,
            )

    def _consume_rate_limit(self):
        now = time.monotonic()
        elapsed = max(0.0, now - self._rate_limit_updated_at)
        self._rate_limit_tokens = min(10.0, self._rate_limit_tokens + elapsed)
        self._rate_limit_updated_at = now
        if self._rate_limit_tokens < 1:
            return False
        self._rate_limit_tokens -= 1
        return True

    async def _send_error(self, code, message, client_id=None):
        await self.send(text_data=json.dumps({
            "type": "error",
            "code": code,
            "message": message,
            "client_id": client_id,
        }))

    async def _mark_read(self):
        try:
            up_to = await self._update_unread_messages()
            if up_to is not None:
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        "type": "private_read",
                        "type_name": "read",
                        "reader": self.username,
                        "reader_id": self.user_id,
                        "up_to": up_to,
                    },
                )
        except Exception:
            logger.exception("Failed to mark messages read for user %s", self.user_id)
            await self._send_error("server_error", "Unable to mark messages read.")

    async def private_message(self, event):
        payload = {
            "message": event["message"],
            "sender": event["sender"],
            "type": "message",
            "id": event["id"],
            "sender_id": event["sender_id"],
            "body": event["body"],
            "created": event["created"],
        }
        if event.get("_origin_channel") == self.channel_name:
            payload["client_id"] = event.get("_client_id")
        await self.send(text_data=json.dumps(payload, ensure_ascii=False))

    async def private_read(self, event):
        await self.send(text_data=json.dumps({
            "type": event["type_name"],
            "reader": event["reader"],
            "reader_id": event["reader_id"],
            "up_to": event["up_to"],
        }))

    @database_sync_to_async
    def _resolve_user(self, username):
        User = get_user_model()
        try:
            other = User.objects.get(username=username)
        except User.DoesNotExist:
            return None
        return {
            "id": other.pk,
            "username": other.username,
            "is_active": other.is_active,
        }

    @database_sync_to_async
    def _save_message(self, body):
        User = get_user_model()
        sender = User.objects.get(pk=self.user_id)
        recipient = User.objects.get(pk=self.other_user_id)
        saved = PrivateMessage.objects.create(
            sender=sender,
            recipient=recipient,
            body=body,
        )
        created = saved.created.isoformat()
        message = {
            "message": saved.body,
            "sender": sender.username,
            "id": saved.pk,
            "sender_id": sender.pk,
            "body": saved.body,
            "created": created,
        }
        preview = re.sub(r"\s+", " ", strip_tags(saved.body)).strip()[:80]
        avatar_url = sender.avatar_url
        parsed_avatar_url = urlsplit(avatar_url)
        sender_avatar = parsed_avatar_url.path
        if not sender_avatar.startswith("/"):
            sender_avatar = f"/{sender_avatar.lstrip('/')}"
        notification = {
            "message": saved.body,
            "sender": sender.username,
            "type": "message",
            "id": saved.pk,
            "sender_id": sender.pk,
            "sender_name": sender.display_name,
            "sender_avatar": sender_avatar,
            "preview": preview,
            "created": created,
            "thread_url": reverse("private-messages", args=[sender.username]),
        }
        return message, notification

    @database_sync_to_async
    def _update_unread_messages(self):
        unread = PrivateMessage.objects.filter(
            sender_id=self.other_user_id,
            recipient_id=self.user_id,
            read=False,
        )
        up_to = unread.aggregate(max_id=Max("pk"))["max_id"]
        if up_to is None:
            return None
        if unread.update(read=True):
            return up_to
        return None


class NotificationConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope["user"]

        if not user.is_authenticated:
            await self.close(code=PrivateChatConsumer.CLOSE_ANONYMOUS)
            return

        self.group_name = f"user_{user.id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if getattr(self, "group_name", None):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def message_notification(self, event):
        await self.send(
            text_data=json.dumps(event["payload"], ensure_ascii=False)
        )

    async def send_notification(self, event):
        await self.send(text_data=json.dumps({
            "message": event["message"],
            "sender": event.get("sender"),
        }, ensure_ascii=False))
