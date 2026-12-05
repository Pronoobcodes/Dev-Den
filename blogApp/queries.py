from django.db.models import Count, Exists, OuterRef
from django.db.models import Q

from .models import Post


def posts_for_cards(request):
    posts = Post.objects.select_related("created_by", "category")
    posts = posts.annotate(
        vote_score=Count("upvotes", distinct=True) - Count("downvotes", distinct=True),
        comment_count=Count("message", distinct=True),
    )
    if request.user.is_authenticated:
        posts = posts.annotate(
            user_upvoted=Exists(Post.upvotes.through.objects.filter(
                post_id=OuterRef("pk"), user_id=request.user.pk
            )),
            user_downvoted=Exists(Post.downvotes.through.objects.filter(
                post_id=OuterRef("pk"), user_id=request.user.pk
            )),
            user_bookmarked=Exists(Post.bookmarks.through.objects.filter(
                post_id=OuterRef("pk"), user_id=request.user.pk
            )),
        )
    return posts
