from django.db.models import Count
from django.utils import timezone

from .models import Post, Message, User


def build_activity_feed(limit=20, type_filter="all", scope="everyone",
                        range_filter="all", q="", current_user=None):
    now = timezone.now()
    types = []

    if type_filter in ("all", "posts"):
        posts = Post.objects.select_related("created_by", "category").all()
        if scope == "mine" and current_user:
            posts = posts.filter(created_by=current_user)
        if range_filter != "all":
            from datetime import timedelta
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
        } for post in posts[:limit])

    if type_filter in ("all", "comments"):
        comments = Message.objects.select_related("user", "post", "post__created_by").all()
        if scope == "mine" and current_user:
            comments = comments.filter(user=current_user)
        if range_filter != "all":
            from datetime import timedelta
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
        } for comment in comments[:limit])

    if type_filter in ("all", "members"):
        users = User.objects.all()
        if scope == "mine" and current_user:
            users = users.filter(pk=current_user.pk)
        if range_filter != "all":
            from datetime import timedelta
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
        } for user in users[:limit])

    # Merge per source and sort once: each source is ordered latest-first.
    types.sort(key=lambda event: event["created"], reverse=True)
    return types
