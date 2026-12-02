import re
from datetime import timedelta
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.db.models import Count, OuterRef, Q, Subquery
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

from chat.models import PrivateMessage


def private_room_name(user_id, other_user_id):
    lower_id, higher_id = sorted((user_id, other_user_id))
    return f"pm_{lower_id}_{higher_id}"


def message_payloads(message):
    sender = message.sender
    created = message.created.isoformat()
    message_event = {
        "message": message.body,
        "sender": sender.username,
        "id": message.pk,
        "sender_id": sender.pk,
        "body": message.body,
        "created": created,
    }

    avatar_path = urlsplit(sender.avatar_url).path
    if not avatar_path.startswith("/"):
        avatar_path = f"/{avatar_path.lstrip('/')}"
    preview = re.sub(r"\s+", " ", strip_tags(message.body)).strip()[:80]
    notification = {
        "message": message.body,
        "sender": sender.username,
        "type": "message",
        "id": message.pk,
        "sender_id": sender.pk,
        "sender_name": sender.display_name,
        "sender_avatar": avatar_path,
        "preview": preview,
        "thread_url": reverse("private-messages", args=[sender.username]),
        "created": created,
    }
    return message_event, notification


def conversation_list(user, q=None, unread_only=False):
    User = get_user_model()
    latest_messages = PrivateMessage.objects.filter(
        Q(sender_id=user.pk, recipient_id=OuterRef("pk"))
        | Q(sender_id=OuterRef("pk"), recipient_id=user.pk)
    ).order_by("-created", "-pk")
    others = User.objects.filter(is_active=True).filter(
        Q(private_sent_messages__recipient_id=user.pk)
        | Q(private_received_messages__sender_id=user.pk)
    )
    query = (q or "").strip()
    if query:
        others = others.filter(
            Q(username__icontains=query) | Q(fullname__icontains=query)
        )
    other_rows = list(
        others.distinct().annotate(
            last_message_id=Subquery(latest_messages.values("pk")[:1]),
            last_time=Subquery(latest_messages.values("created")[:1]),
        )
    )
    if not other_rows:
        return []

    other_ids = [other.pk for other in other_rows]
    unread_counts = {
        row["sender_id"]: row["unread_count"]
        for row in PrivateMessage.objects.filter(
            recipient_id=user.pk,
            sender_id__in=other_ids,
            read=False,
        ).values("sender_id").annotate(unread_count=Count("pk"))
    }
    last_message_ids = [
        other.last_message_id for other in other_rows if other.last_message_id
    ]
    last_messages = {
        message.pk: message
        for message in PrivateMessage.objects.filter(
            pk__in=last_message_ids
        ).select_related("sender", "recipient")
    }

    conversations = []
    for other in other_rows:
        last_message = last_messages.get(other.last_message_id)
        if last_message is None:
            continue
        unread_count = unread_counts.get(other.pk, 0)
        if unread_only and unread_count == 0:
            continue
        conversations.append({
            "other": other,
            "last_message": last_message,
            "last_time": other.last_time,
            "unread_count": unread_count,
            "last_from_me": last_message.sender_id == user.pk,
            "last_read": last_message.read,
        })
    conversations.sort(
        key=lambda item: (item["last_time"], item["last_message"].pk),
        reverse=True,
    )
    return conversations


def thread_context(user, other, before=None, limit=50, first_unread_id=None):
    pair_messages = PrivateMessage.objects.filter(
        Q(sender_id=user.pk, recipient_id=other.pk)
        | Q(sender_id=other.pk, recipient_id=user.pk)
    )
    if first_unread_id is not None:
        first_unread_id = pair_messages.filter(pk=first_unread_id).values_list(
            "pk", flat=True
        ).first()
    if first_unread_id is None:
        first_unread_id = pair_messages.filter(
            sender_id=other.pk,
            recipient_id=user.pk,
            read=False,
        ).order_by("created", "pk").values_list("pk", flat=True).first()

    page_messages = pair_messages
    if before is not None:
        page_messages = page_messages.filter(pk__lt=before)
    fetched = list(
        page_messages.select_related("sender", "recipient")
        .order_by("-created", "-pk")[:limit + 1]
    )
    has_more = len(fetched) > limit
    messages = list(reversed(fetched[:limit]))

    day_groups = []
    for message in messages:
        local_created = timezone.localtime(message.created)
        day = local_created.date()
        if not day_groups or day_groups[-1]["date"] != day:
            if day == timezone.localdate():
                day_label = "Today"
            elif day == timezone.localdate() - timedelta(days=1):
                day_label = "Yesterday"
            else:
                day_label = day.strftime("%b %d, %Y").replace(" 0", " ")
            day_groups.append({
                "date": day,
                "label": day_label,
                "messages": [],
            })
        message.local_time = local_created.strftime("%H:%M")
        message.day_label = day_groups[-1]["label"]
        day_groups[-1]["messages"].append(message)

    for day_group in day_groups:
        group_messages = day_group["messages"]
        for index, message in enumerate(group_messages):
            next_message = group_messages[index + 1] if index + 1 < len(group_messages) else None
            message.group_last = (
                next_message is None
                or next_message.sender_id != message.sender_id
            )
            message.show_avatar = message.sender_id == other.pk and message.group_last

    return {
        "messages": messages,
        "day_groups": day_groups,
        "has_more": has_more,
        "first_unread_id": first_unread_id,
        "oldest_message_id": messages[0].pk if messages else None,
    }
