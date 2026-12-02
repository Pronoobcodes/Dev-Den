from datetime import timedelta

from django.utils import timezone

from .models import Post, Message, User


def build_activity_feed(limit=20, type_filter="all", scope="everyone",
                        range_filter="all", q="", current_user=None):
    now = timezone.now()
    types = []
    colors = {"post": "#818cf8", "comment": "#34d399", "member": "#22d3ee"}

    if type_filter in ("all", "posts"):
        posts = Post.objects.select_related("created_by", "category").order_by("-created")
        if scope == "mine" and current_user:
            posts = posts.filter(created_by=current_user)
        if range_filter != "all":
            days = {"today": 1, "week": 7, "month": 30}.get(range_filter)
            if days:
                posts = posts.filter(created__gte=now - timedelta(days=days))
        if q:
            posts = posts.filter(created_by__username__icontains=q) | posts.filter(title__icontains=q)
        types.extend({
            "type": "post",
            "actor": post.created_by,
            "post": post,
            "text": post.title,
            "created": post.created,
            "color": colors["post"],
        } for post in posts[:limit])

    if type_filter in ("all", "comments"):
        comments = Message.objects.select_related("user", "post", "post__created_by").order_by("-created")
        if scope == "mine" and current_user:
            comments = comments.filter(user=current_user)
        if range_filter != "all":
            days = {"today": 1, "week": 7, "month": 30}.get(range_filter)
            if days:
                comments = comments.filter(created__gte=now - timedelta(days=days))
        if q:
            comments = comments.filter(user__username__icontains=q) | comments.filter(post__title__icontains=q)
        types.extend({
            "type": "comment",
            "actor": comment.user,
            "post": comment.post,
            "text": comment.body,
            "created": comment.created,
            "color": colors["comment"],
        } for comment in comments[:limit])

    if type_filter in ("all", "members"):
        users = User.objects.order_by("-date_joined")
        if scope == "mine" and current_user:
            users = users.filter(pk=current_user.pk)
        if range_filter != "all":
            days = {"today": 1, "week": 7, "month": 30}.get(range_filter)
            if days:
                users = users.filter(date_joined__gte=now - timedelta(days=days))
        if q:
            users = users.filter(username__icontains=q)
        types.extend({
            "type": "member",
            "actor": user,
            "post": None,
            "text": "joined the community",
            "created": user.date_joined,
            "color": colors["member"],
        } for user in users[:limit])

    # Merge per source and sort once: each source is ordered latest-first.
    types.sort(key=lambda event: event["created"], reverse=True)
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    for index, event in enumerate(types):
        created_day = timezone.localtime(event["created"]).date()
        event["day_label"] = "Today" if created_day == today else (
            "Yesterday" if created_day == yesterday else created_day.strftime("%b %d, %Y").replace(" 0", " ")
        )
        event["stagger_ms"] = min(index, 12) * 35
    return types
