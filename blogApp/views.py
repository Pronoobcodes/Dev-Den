from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse
from django.core.exceptions import ValidationError
from django.db.models import F, Q, Count, Exists, OuterRef
from django.db.models.functions import TruncDate
from django.core.paginator import Paginator
from django.utils import timezone
from django.utils.http import urlencode, url_has_allowed_host_and_scheme
from datetime import timedelta
from django.urls import reverse
from django.shortcuts import render
from django.contrib.auth import login, logout, authenticate, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.conf import settings
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.templatetags.static import static
from .models import Post, Category, Message, User
from chat.models import PrivateMessage
from .messaging import (
    conversation_list,
    message_payloads,
    private_room_name,
    thread_context,
)
from .forms import (
    CommentForm,
    EmailLoginForm,
    EmailSettingsForm,
    PostForm,
    ProfileSettingsForm,
    RegistrationForm,
    validate_username,
)
from .markup import excerpt_from, render_markdown_document
from django.views.decorators.http import require_GET, require_POST
from .queries import posts_for_cards
from .activity import build_activity_feed, build_profile_activity, build_profile_heatmap
from .htmx_utils import render_htmx, htmx_toast, htmx_redirect
# Create your views here.


def _chat_config(current_user, other=None):
    chat_user = other if other and other.pk != current_user.pk else None
    return {
        "current_user_id": current_user.pk,
        "current_username": current_user.username,
        "other_user_id": chat_user.pk if chat_user else None,
        "other_username": chat_user.username if chat_user else "",
        "other_name": chat_user.display_name if chat_user else "",
        "other_avatar": chat_user.avatar_url if chat_user else "",
        "socket_path": f"/ws/pm/{chat_user.username}/" if chat_user else "",
        "send_url": (
            reverse("send-private-message", args=[chat_user.username])
            if chat_user else ""
        ),
    }


def register_view(request):
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="blogApp.backends.EmailBackend")
        return redirect("home")
    return render(
        request,
        "blogApp/auth.html",
        _auth_page_context(form, "register"),
    )


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    form = EmailLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = authenticate(
            request,
            email=form.cleaned_data["email"].lower(),
            password=form.cleaned_data["password"],
        )
        if user is not None:
            login(request, user, backend="blogApp.backends.EmailBackend")
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect("home")
        form.add_error(None, "Invalid email or password.")
    return render(
        request,
        "blogApp/auth.html",
        _auth_page_context(
            form,
            "login",
            request.POST.get("next") or request.GET.get("next", ""),
        ),
    )


def _auth_page_context(form, mode, next_url=""):
    return {
        "form": form,
        "auth_mode": mode,
        "next_url": next_url,
        "member_count": User.objects.count(),
        "post_count": Post.objects.count(),
        "category_count": Category.objects.count(),
        "featured_post": Post.objects.select_related(
            "created_by", "category"
        ).order_by("-created").first(),
        "recent_members": User.objects.order_by("-date_joined")[:3],
    }


@require_GET
def username_status_view(request):
    username = request.GET.get("username", "").strip()
    invalid = False
    available = False
    if username:
        try:
            validate_username(username)
        except ValidationError:
            invalid = True
        else:
            users = User.objects.filter(username__iexact=username)
            if request.user.is_authenticated:
                users = users.exclude(pk=request.user.pk)
            available = not users.exists()
    return render(
        request,
        "blogApp/partials/username_status.html",
        {"username": username, "invalid": invalid, "available": available},
    )


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You've been logged out. See you soon!")
    return redirect('home')




def home_view(request):
    q = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    sort = request.GET.get("sort", "newest")
    time_filter = request.GET.get("time", "all")
    author = request.GET.get("author", "").strip()
    if sort not in {"newest", "top", "discussed", "trending"}:
        sort = "newest"
    if time_filter not in {"today", "week", "month", "all"}:
        time_filter = "all"

    posts = posts_for_cards(request)
    if q:
        posts = posts.filter(Q(title__icontains=q) | Q(description__icontains=q))
    if category_id:
        try:
            posts = posts.filter(category_id=int(category_id))
        except (TypeError, ValueError):
            category_id = ""
    if author:
        posts = posts.filter(created_by__username=author)
    now = timezone.now()
    if time_filter == "today":
        posts = posts.filter(created__date=now.date())
    elif time_filter == "week":
        posts = posts.filter(created__gte=now - timedelta(days=7))
    elif time_filter == "month":
        posts = posts.filter(created__gte=now - timedelta(days=30))

    if sort == "top":
        posts = posts.order_by("-vote_score", "-created")
    elif sort == "discussed":
        posts = posts.order_by("-comment_count", "-created")
    elif sort == "trending":
        recent = posts.filter(created__gte=now - timedelta(days=14)).order_by("-created")
        posts = recent.annotate(trending_score=Count("upvotes", distinct=True) + Count("message", distinct=True) - Count("downvotes", distinct=True)).order_by("-trending_score", "-created")
    else:
        posts = posts.order_by("-created")

    page_number = request.GET.get("page", 1)
    try:
        page_number = int(page_number)
    except (TypeError, ValueError):
        page_number = 1
    paginator = Paginator(posts, 10)
    page = paginator.get_page(page_number)

    categories = Category.objects.annotate(post_count=Count("post", distinct=True)).order_by("name")
    author_choices = User.objects.annotate(post_count=Count("post", distinct=True)).filter(post_count__gt=0).order_by("-post_count")[:20]
    top_contributors = User.objects.annotate(
        post_count=Count("post", distinct=True),
        positive_votes=Count("post__upvotes", distinct=True),
        negative_votes=Count("post__downvotes", distinct=True),
        contribution_score=Count("post__upvotes", distinct=True) - Count("post__downvotes", distinct=True),
    ).filter(post_count__gt=0).order_by("-contribution_score", "-post_count")[:5]
    top_contributors = [user for user in top_contributors if user.contribution_score > 0][:5]

    recent_posts = list(Post.objects.select_related("created_by").order_by("-created")[:4])
    recent_comments = list(Message.objects.select_related("user", "post").order_by("-created")[:4])
    recent_members = list(User.objects.order_by("-date_joined")[:4])
    activity_items = []
    for post in recent_posts:
        activity_items.append({"type":"post","actor":post.created_by,"post":post,"created":post.created})
    for comment in recent_comments:
        activity_items.append({"type":"comment","actor":comment.user,"post":comment.post,"created":comment.created})
    for user in recent_members:
        activity_items.append({"type":"member","actor":user,"post":None,"created":user.date_joined})
    activity_items.sort(key=lambda item:item["created"], reverse=True)
    recent_activity = activity_items[:4]

    context = {
        "posts": page.object_list, "page_obj": page, "next_page": page.next_page_number() if page.has_next() else None,
        "categories": categories, "author_choices": author_choices,
        "top_contributors": top_contributors, "recent_activity": recent_activity,
        "site_stats": {"posts": Post.objects.count(), "members": User.objects.count(), "categories": Category.objects.count()},
        "q": q, "category_id": category_id, "sort": sort, "time_filter": time_filter, "author": author,
    }
    if request.htmx and not request.htmx.boosted:
        partial = "blogApp/partials/post_feed.html" if page_number == 1 else "blogApp/partials/post_cards_page.html"
        return render_htmx(request, "blogApp/pages/home.html", partial, context)
    return render_htmx(request, "blogApp/pages/home.html", "blogApp/partials/post_feed.html", context)


def post_view(request, pk):
    post = get_object_or_404(
        Post.objects.select_related("category", "created_by"),
        pk=pk,
    )
    if request.method == 'POST':
        if not request.user.is_authenticated:
            if request.htmx:
                return htmx_redirect(
                    reverse("login") + "?" + urlencode({"next": request.get_full_path()})
                )
            return redirect("login")

        comment_form = CommentForm(request.POST)
        if comment_form.is_valid():
            message = comment_form.save(commit=False)
            message.user = request.user
            message.post = post
            message.save()
            post.participants.add(request.user)
            if request.htmx and not request.htmx.boosted:
                post = posts_for_cards(request).get(pk=post.pk)
                response = render_htmx(
                    request,
                    "blogApp/pages/post_detail.html",
                    "blogApp/partials/post_detail_comment_response.html",
                    {"post": post, "message": message},
                )
                return htmx_toast(response, "Comment posted")
            messages.success(request, "Comment posted")
            return redirect("post", pk=post.pk)

        if request.htmx and not request.htmx.boosted:
            response = render_htmx(
                request,
                "blogApp/pages/post_detail.html",
                "blogApp/partials/post_detail_comment_form.html",
                {"post": post, "comment_form": comment_form},
            )
            response["HX-Retarget"] = "#comment-form-container"
            response["HX-Reswap"] = "outerHTML"
            return response
    elif request.method == "GET":
        if not request.htmx or request.htmx.boosted:
            Post.objects.filter(pk=post.pk).update(views=F("views") + 1)

    post = posts_for_cards(request).get(pk=post.pk)
    comment_sort = request.GET.get("sort", "top")
    if comment_sort not in {"top", "newest", "oldest"}:
        comment_sort = "top"
    comments = Message.objects.filter(post=post).select_related("user")
    if comment_sort == "oldest":
        comments = comments.order_by("created", "pk")
    else:
        comments = comments.order_by("-created", "-pk")
    comments_page = Paginator(comments, 6).get_page(request.GET.get("page", 1))
    if request.htmx and not request.htmx.boosted:
        partial = (
            "blogApp/partials/post_detail_comment_page.html"
            if "page" in request.GET
            else "blogApp/partials/post_detail_comments.html"
        )
        return render_htmx(
            request,
            "blogApp/pages/post_detail.html",
            partial,
            {
                "post": post,
                "comments_page": comments_page,
                "comment_sort": comment_sort,
                "comment_form": CommentForm(),
            },
        )

    rendered_body, toc = render_markdown_document(post.description, code_tools=True)
    author_post_count = (
        Post.objects.filter(created_by=post.created_by).count()
        if post.created_by_id else 0
    )
    related_posts = (
        posts_for_cards(request)
        .filter(category_id=post.category_id)
        .exclude(pk=post.pk)
        .order_by("-created")[:3]
        if post.category_id else Post.objects.none()
    )
    context = {
        "post": post,
        "comments_page": comments_page,
        "comment_sort": comment_sort,
        "comment_form": CommentForm(),
        "rendered_body": rendered_body,
        "toc": toc,
        "author_post_count": author_post_count,
        "related_posts": related_posts,
    }
    if request.method == "POST":
        context["comment_form"] = comment_form
        if not comment_form.is_valid():
            return render(request, "blogApp/pages/post_detail.html", context, status=400)
    return render_htmx(
        request,
        "blogApp/pages/post_detail.html",
        "blogApp/partials/post_detail_comments.html",
        context,
    )


def profile_view(request, pk):
    profile_user = get_object_or_404(User, pk=pk)
    is_owner = request.user.is_authenticated and request.user.pk == profile_user.pk
    active_tab = request.GET.get("tab", "posts")
    available_tabs = {"posts", "comments", "activity"}
    if is_owner:
        available_tabs.update({"upvoted", "bookmarks"})
    if active_tab not in available_tabs:
        active_tab = "posts"

    try:
        page_number = int(request.GET.get("page", 1))
    except (TypeError, ValueError):
        page_number = 1
    page_number = min(max(page_number, 1), 250)
    page_size = 8
    sort = request.GET.get("sort", "newest")
    if sort not in {"newest", "top", "discussed"}:
        sort = "newest"

    tab_page = None
    if active_tab == "posts":
        posts = Post.objects.filter(created_by=profile_user).select_related(
            "created_by", "category"
        ).annotate(
            upvote_total=Count("upvotes", distinct=True),
            downvote_total=Count("downvotes", distinct=True),
            comment_count=Count("message", distinct=True),
        )
        if sort == "top":
            posts = posts.order_by(
                (F("upvote_total") - F("downvote_total")).desc(), "-created"
            )
        elif sort == "discussed":
            posts = posts.order_by("-comment_count", "-created")
        else:
            posts = posts.order_by("-created")
        tab_page = Paginator(posts, page_size).get_page(page_number)
    elif active_tab == "comments":
        comments = Message.objects.filter(user=profile_user).select_related(
            "post", "post__category", "post__created_by"
        ).order_by("-created")
        tab_page = Paginator(comments, page_size).get_page(page_number)
    elif active_tab == "upvoted":
        posts = Post.objects.filter(upvotes=profile_user).select_related(
            "created_by", "category"
        ).order_by("-created")
        tab_page = Paginator(posts, page_size).get_page(page_number)
    elif active_tab == "bookmarks":
        posts = Post.objects.filter(bookmarks=profile_user).select_related(
            "created_by", "category"
        ).order_by("-created")
        tab_page = Paginator(posts, page_size).get_page(page_number)
    else:
        event_limit = page_number * page_size + 1
        events = build_profile_activity(profile_user, limit=event_limit)
        tab_page = Paginator(events, page_size).get_page(page_number)

    top_categories = list(Category.objects.filter(
        post__created_by=profile_user
    ).annotate(
        post_count=Count("post", distinct=True)
    ).order_by("-post_count", "name")[:4])
    max_category_posts = max(
        (category.post_count for category in top_categories),
        default=1,
    )
    for category in top_categories:
        category.bar_width = round(category.post_count * 100 / max_category_posts)

    context = {
        "profile_user": profile_user,
        "is_owner": is_owner,
        "active_tab": active_tab,
        "tab_page": tab_page,
        "sort": sort,
        "post_count": profile_user.post_set.count(),
        "comment_count": profile_user.message_set.count(),
        "karma": profile_user.karma,
        "days_joined": max(
            0,
            (timezone.localdate() - timezone.localtime(profile_user.date_joined).date()).days,
        ) if profile_user.date_joined else 0,
        "top_categories": top_categories,
        "heatmap": build_profile_heatmap(profile_user),
    }
    if getattr(request, "htmx", None) and not request.htmx.boosted:
        return render(request, "blogApp/partials/profile_tab_content.html", context)
    return render(request, "blogApp/profile_page.html", context)


@login_required(login_url='login')
def create_post_view(request):
    form = PostForm()
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            category = _get_or_create_post_category(form.cleaned_data["category"])
            post = form.save(commit=False)
            post.created_by = request.user
            post.category = category
            post.save()
            messages.success(request, "Post published")
            return redirect("post", pk=post.pk)

    context = _post_form_context(request, form)
    return render_htmx(
        request,
        "blogApp/pages/post_form.html",
        "blogApp/pages/post_form.html",
        context,
    )


@login_required(login_url='login')
def update_post_view(request, pk):
    post = get_object_or_404(Post, pk=pk)

    if request.user != post.created_by:
        return HttpResponse("You are not allowed", status=403)
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            category = _get_or_create_post_category(form.cleaned_data["category"])
            post = form.save(commit=False)
            post.category = category
            post.save()
            messages.success(request, "Post updated")
            return redirect("post", pk=post.pk)
    else:
        form = PostForm(
            instance=post,
            initial={"category": post.category.name if post.category else ""},
        )
    context = _post_form_context(request, form, post=post)
    return render_htmx(
        request,
        "blogApp/pages/post_form.html",
        "blogApp/pages/post_form.html",
        context,
    )


def _get_or_create_post_category(name):
    category = Category.objects.filter(name__iexact=name).order_by("pk").first()
    return category or Category.objects.create(name=name)


def _post_form_context(request, form, post=None):
    image_url = post.image.url if post and post.image else ""
    image_name = post.image.name.rsplit("/", 1)[-1] if post and post.image else ""
    title = form["title"].value() or ""
    description = form["description"].value() or ""
    category_name = form["category"].value() or ""
    category = Category.objects.filter(name__iexact=category_name).order_by("pk").first()
    word_count = len(description.split())
    return {
        "form": form,
        "post": post,
        "categories": Category.objects.order_by("name"),
        "preview_title": title,
        "preview_description": description,
        "preview_category": category_name,
        "preview_category_color": category.color if category else "blue",
        "preview_excerpt": excerpt_from(description, 190),
        "preview_read_time": max(1, round(word_count / 200)),
        "preview_author": request.user,
        "editor_initial_state": {
            "editing": post is not None,
            "title": title,
            "description": description,
            "category": category_name,
            "imageUrl": image_url,
            "imageName": image_name,
            "draftKey": f"devblog-post-draft-{request.user.pk}-{post.pk if post else 'new'}",
            "cancelUrl": reverse("post", args=[post.pk]) if post else reverse("home"),
            "deleteUrl": reverse("delete-post", args=[post.pk]) if post else "",
        },
    }


@login_required(login_url="login")
@require_POST
def post_preview_view(request):
    title = request.POST.get("title", "").strip()
    description = request.POST.get("description", "")
    category_name = request.POST.get("category", "").strip()
    category = Category.objects.filter(name__iexact=category_name).order_by("pk").first()
    word_count = len(description.split())
    return render(
        request,
        "blogApp/partials/post_form_preview.html",
        {
            "preview_title": title,
            "preview_description": description,
            "preview_category": category_name,
            "preview_category_color": category.color if category else "blue",
            "preview_excerpt": excerpt_from(description, 190),
            "preview_read_time": max(1, round(word_count / 200)),
            "preview_author": request.user,
        },
    )


def delete_post_view(request, pk):
    if not request.user.is_authenticated:
        if request.htmx:
            return htmx_redirect(reverse("login") + "?next=" + request.path)
        return redirect("login")
    post = get_object_or_404(Post, id=pk)
    if request.user != post.created_by:
        if request.htmx:
            return HttpResponse("You are not allowed", status=403)
        return HttpResponse('You are not allowed', status=403)
    if request.method == 'POST':
        post.delete()
        messages.success(request, "Post deleted")
        return redirect('home')
    return render(request, 'blogApp/delete.html', {'obj':post})


@login_required(login_url='login')
def update_message_view(request, pk):
    message = get_object_or_404(Message, id=pk)

    if request.user != message.user:
        return HttpResponse('You are not allowed')

    post = message.post  
    post_messages = post.message_set.all()  
    participants = post.participants.all()  

    if request.method == 'POST':
        form = CommentForm(request.POST, instance=message)
        if not form.is_valid():
            return HttpResponse(
                "Comment text is required and must be 2,000 characters or fewer.",
                status=400,
            )
        message = form.save()
        if request.htmx and not request.htmx.boosted:
            response = render_htmx(
                request,
                "blogApp/pages/post_detail.html",
                "blogApp/partials/post_detail_comment.html",
                {"post": post, "message": message},
            )
            return htmx_toast(response, "Comment updated")
        return redirect('post', pk=post.id)

    
    context = {
        'post': post,
        'post_messages': post_messages,
        'participants': participants,
        'edit_message_body': message.body  
    }
    return render(request, 'blogApp/post.html', context)


@login_required(login_url='login')
def delete_message_view(request, pk):
    message = get_object_or_404(Message, id=pk)
    if request.user != message.user:
        return HttpResponse('You are not allowed')
    if request.method == 'POST':
        post_id = message.post_id
        message.delete()
        if request.htmx and not request.htmx.boosted:
            post = posts_for_cards(request).get(pk=post_id)
            response = render_htmx(
                request,
                "blogApp/pages/post_detail.html",
                "blogApp/partials/post_detail_comment_counts.html",
                {"post": post},
            )
            return htmx_toast(response, "Comment deleted")
        return redirect('post', pk=post_id)
    return render(request, 'blogApp/delete.html', {'obj':message})


@login_required(login_url='login')
def update_user_view(request):
    user = request.user
    profile_form = ProfileSettingsForm(instance=user)
    email_form = EmailSettingsForm(instance=user)
    password_form = PasswordChangeForm(user)
    active_section = request.POST.get("form_type", "profile") if request.method == "POST" else "profile"

    if request.method == "POST":
        if active_section == "profile":
            profile_form = ProfileSettingsForm(
                request.POST, request.FILES, instance=user
            )
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, "Profile updated.")
                return redirect("update-user")
        elif active_section == "account":
            email_form = EmailSettingsForm(request.POST, instance=user)
            if email_form.is_valid():
                email_form.save()
                messages.success(request, "Email address updated.")
                return redirect("update-user")
        elif active_section == "password":
            password_form = PasswordChangeForm(user, request.POST)
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, "Password updated.")
                return redirect("update-user")
        else:
            return HttpResponse("Unknown settings section.", status=400)

    profile_completeness = _profile_completeness(user)
    for field in password_form.fields.values():
        field.widget.attrs.setdefault(
            "class",
            "input-field h-10 w-full rounded-xl bg-black/20 px-3 text-xs",
        )
    return render(
        request,
        "blogApp/update_user_page.html",
        {
            "profile_form": profile_form,
            "email_form": email_form,
            "password_form": password_form,
            "active_section": active_section,
            "profile_completeness": profile_completeness,
            "profile_dasharray": f"{profile_completeness * 2.136:.2f}",
            "default_avatar_url": static("media/images/avatar.svg"),
        },
    )


def _profile_completeness(user):
    complete = [
        bool(user.fullname),
        bool(user.bio),
        bool(user.avatar and str(user.avatar) != "static/media/images/avatar.svg"),
        bool(user.location),
        bool(user.website),
    ]
    return round(sum(complete) * 100 / len(complete))


def category_page_view(request):
    q = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "posts")
    view_name = request.GET.get("view", "grid")
    selected_id = request.GET.get("selected", "")
    if sort not in {"posts", "active", "alpha", "newest"}:
        sort = "posts"
    if view_name not in {"grid", "list"}:
        view_name = "grid"
    now = timezone.now()
    categories = Category.objects.annotate(
        post_count=Count("post", distinct=True),
        contributor_count=Count("post__created_by", distinct=True),
        recent_count=Count("post", filter=Q(post__created__gte=now-timedelta(days=7)), distinct=True),
    )
    if q:
        categories = categories.filter(Q(name__icontains=q) | Q(description__icontains=q))
    if sort == "active":
        categories = categories.order_by("-recent_count", "-post_count")
    elif sort == "alpha":
        categories = categories.order_by("name")
    elif sort == "newest":
        categories = categories.order_by("-id")
    else:
        categories = categories.order_by("-post_count", "name")
    categories = list(categories)

    spotlight = max(categories, key=lambda item:(item.recent_count,item.post_count)) if categories else None
    if selected_id:
        try:
            selected = next((cat for cat in categories if cat.pk == int(selected_id)), None)
        except (TypeError, ValueError):
            selected = None
    else:
        selected = spotlight
    selected_posts = posts_for_cards(request).filter(category=selected).order_by("-created")[:4] if selected else []
    spotlight_posts = list(posts_for_cards(request).filter(category=spotlight).order_by("-created")[:3]) if spotlight else []
    for index, post in enumerate(spotlight_posts):
        post.stack_top_px = index * 46
        post.stack_right_px = index * 8
    context = {"categories":categories,"spotlight":spotlight,"spotlight_posts":spotlight_posts,"selected":selected,"selected_posts":selected_posts,
               "preview_open":bool(selected_id and selected),"selected_id":selected.pk if selected_id and selected else "",
               "q":q,"sort":sort,"view":view_name,"total_posts":Post.objects.count()}
    if request.htmx and not request.htmx.boosted:
        if selected_id:
            return render(request, "blogApp/partials/category_posts.html", context)
        return render(request, "blogApp/partials/category_grid.html", context)
    return render_htmx(request, "blogApp/pages/categories.html", "blogApp/partials/category_grid.html", context)


def activity_page_view(request):
    type_filter = request.GET.get("type", "all")
    scope = request.GET.get("scope", "everyone")
    range_filter = request.GET.get("range", "all")
    q = request.GET.get("q", "").strip()
    if type_filter not in {"all","posts","comments","members"}:
        type_filter = "all"
    if scope not in {"everyone","mine"}:
        scope = "everyone"
    if range_filter not in {"today","week","month","all"}:
        range_filter = "all"
    anonymous_mine = not request.user.is_authenticated and scope == "mine"
    if anonymous_mine:
        scope = "everyone"

    now = timezone.now()
    since = request.GET.get("since")
    if since:
        from django.utils.dateparse import parse_datetime
        since_dt = parse_datetime(since)
        if since_dt:
            newer = []
            for event in build_activity_feed(limit=20, type_filter=type_filter, scope=scope,
                                             range_filter=range_filter, q=q,
                                             current_user=request.user if request.user.is_authenticated else None):
                if event["created"] > since_dt:
                    newer.append(event)
            if newer:
                response = render(request, "blogApp/partials/activity_new_banner.html", {"new_count":len(newer)})
                return response
            return HttpResponse(status=204)

    page_number = request.GET.get("page", 1)
    try:
        page_number = int(page_number)
    except (TypeError, ValueError):
        page_number = 1
    events = build_activity_feed(limit=max(20, page_number*20), type_filter=type_filter, scope=scope,
                                 range_filter=range_filter, q=q,
                                 current_user=request.user if request.user.is_authenticated else None)
    page_events = events[(page_number-1)*20:page_number*20]
    if page_number == 1:
        newest_event = events[0]["created"] if events else now
    else:
        newest_event = now

    today = now.date()
    today_start = timezone.make_aware(timezone.datetime.combine(today, timezone.datetime.min.time()))
    week_start = today_start - timedelta(days=7)
    month_start = today_start - timedelta(days=30)
    heatmap_counts = {}
    for model, field, in ((Post, "created"), (Message, "created"), (User, "date_joined")):
        rows = model.objects.filter(**{f"{field}__gte": today_start-timedelta(days=84)}).annotate(day=TruncDate(field)).values("day").annotate(count=Count("pk"))
        for row in rows:
            heatmap_counts[row["day"]] = heatmap_counts.get(row["day"], 0) + row["count"]
    levels = sorted(value for value in heatmap_counts.values() if value > 0)
    quartiles = [
        levels[max(0, (len(levels) * quartile + 3) // 4 - 1)]
        for quartile in (1, 2, 3)
    ] if levels else []
    def heat_level(count):
        if count <= 0 or not quartiles:
            return 0
        return 1 + sum(count > threshold for threshold in quartiles)
    heatmap = []
    for offset in range(83,-1,-1):
        day = today-timedelta(days=offset)
        count = heatmap_counts.get(day,0)
        heatmap.append({"date":day,"count":count,"level":heat_level(count)})

    week_posts = posts_for_cards(request).filter(created__gte=week_start).annotate(
        activity_score=Count("upvotes",distinct=True)+Count("message",distinct=True)-Count("downvotes",distinct=True)
    ).order_by("-activity_score","-created")[:5]
    top_authors = User.objects.annotate(
        post_count=Count("post",filter=Q(post__created__gte=week_start),distinct=True),
        comment_count=Count("message",filter=Q(message__created__gte=week_start),distinct=True),
    ).annotate(activity_score=Count("post",filter=Q(post__created__gte=week_start),distinct=True)+Count("message",filter=Q(message__created__gte=week_start),distinct=True)).order_by("-activity_score","-post_count")[:5]
    active_categories = Category.objects.annotate(post_count=Count("post",filter=Q(post__created__gte=month_start),distinct=True)).filter(post_count__gt=0).order_by("-post_count")[:5]

    context = {
        "events":page_events,"next_page":page_number+1 if len(events) > page_number*20 else None,
        "has_next":len(events)>page_number*20,"since":newest_event.isoformat(),
        "type_filter":type_filter,"scope":scope,"range_filter":range_filter,"q":q,
        "activity_types":(("all","All"),("posts","Posts"),("comments","Comments"),("members","Members")),
        "anonymous_mine":anonymous_mine,
        "stats_today":{"posts":Post.objects.filter(created__gte=today_start).count(),
                       "comments":Message.objects.filter(created__gte=today_start).count(),
                       "members":User.objects.filter(date_joined__gte=today_start).count()},
        "your_stats":{
            "posts":Post.objects.filter(created_by=request.user).count(),
            "comments":Message.objects.filter(user=request.user).count(),
            "karma":request.user.karma,
        } if request.user.is_authenticated else None,
        "heatmap":heatmap,"heat_level":heat_level,
        "today":today,
        "trending_posts":week_posts,"top_contributors":top_authors,"active_categories":active_categories,
    }
    if request.htmx and not request.htmx.boosted:
        partial = "blogApp/partials/activity_list.html" if page_number == 1 else "blogApp/partials/activity_items_page.html"
        return render_htmx(request, "blogApp/pages/activity.html", partial, context)
    return render_htmx(request, "blogApp/pages/activity.html", "blogApp/partials/activity_list.html", context)


def upvote_post_view(request, pk):
    if not request.user.is_authenticated:
        if request.htmx:
            return htmx_redirect(reverse("login") + "?next=" + request.path)
        return redirect("login")
    post = get_object_or_404(Post, id=pk)
    # TODO: remove GET support in cleanup step.
    if request.method in ("POST", "GET"):
        post.downvotes.remove(request.user)
        if post.upvotes.filter(pk=request.user.pk).exists():
            post.upvotes.remove(request.user)
        else:
            post.upvotes.add(request.user)
    if request.htmx:
        post = posts_for_cards(request).get(pk=post.pk)
        layout = request.POST.get("layout", "card")
        if layout not in {"card", "detail-rail", "detail-mobile"}:
            layout = "card"
        return render(request, "blogApp/partials/vote_buttons.html", {
            "post": post,
            "vote_layout": layout,
        })
    return redirect("post", pk=post.id)


def downvote_post_view(request, pk):
    if not request.user.is_authenticated:
        if request.htmx:
            return htmx_redirect(reverse("login") + "?next=" + request.path)
        return redirect("login")
    post = get_object_or_404(Post, id=pk)
    # TODO: remove GET support in cleanup step.
    if request.method in ("POST", "GET"):
        post.upvotes.remove(request.user)
        if post.downvotes.filter(pk=request.user.pk).exists():
            post.downvotes.remove(request.user)
        else:
            post.downvotes.add(request.user)
    if request.htmx:
        post = posts_for_cards(request).get(pk=post.pk)
        layout = request.POST.get("layout", "card")
        if layout not in {"card", "detail-rail", "detail-mobile"}:
            layout = "card"
        return render(request, "blogApp/partials/vote_buttons.html", {
            "post": post,
            "vote_layout": layout,
        })
    return redirect("post", pk=post.id)


def toggle_bookmark_view(request, pk):
    if not request.user.is_authenticated:
        if request.htmx:
            return htmx_redirect(reverse("login") + "?next=" + request.path)
        return redirect("login")
    if request.method != "POST":
        return HttpResponse(status=405)
    post = get_object_or_404(Post, pk=pk)
    if post.bookmarks.filter(pk=request.user.pk).exists():
        post.bookmarks.remove(request.user)
        message = "Bookmark removed"
    else:
        post.bookmarks.add(request.user)
        message = "Bookmarked"
    post = posts_for_cards(request).get(pk=post.pk)
    layout = request.POST.get("layout", "card")
    if layout not in {"card", "detail"}:
        layout = "card"
    response = render(request, "blogApp/partials/bookmark_button.html", {
        "post": post,
        "bookmark_layout": layout,
    })
    return htmx_toast(response, message)


def search_suggest_view(request):
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return render(request, "blogApp/partials/search_results.html", {"q":"","posts":[],"categories":[],"users":[]})
    posts = Post.objects.select_related("category").filter(
        Q(title__icontains=q) | Q(description__icontains=q)
    ).order_by("-created")[:5]
    categories = Category.objects.filter(Q(name__icontains=q) | Q(description__icontains=q)).order_by("name")[:4]
    users = User.objects.filter(Q(username__icontains=q) | Q(fullname__icontains=q)).order_by("username")[:4]
    return render(request, "blogApp/partials/search_results.html",
                  {"q":q,"posts":posts,"categories":categories,"users":users})


@login_required(login_url='login')
@require_GET
def private_messages_view(request, username):
    other = get_object_or_404(User, username=username, is_active=True)
    before = request.GET.get("before")
    if before:
        try:
            before = int(before)
        except (TypeError, ValueError):
            before = None
        if before is not None and before <= 0:
            before = None
    else:
        before = None
    unread_marker = request.GET.get("unread_marker")
    try:
        unread_marker = int(unread_marker)
    except (TypeError, ValueError):
        unread_marker = None

    if other.pk == request.user.pk:
        thread = {
            "messages": [],
            "day_groups": [],
            "has_more": False,
            "first_unread_id": None,
            "oldest_message_id": None,
        }
    else:
        thread = thread_context(
            request.user,
            other,
            before=before,
            first_unread_id=unread_marker if before is not None else None,
        )
        if before is None and thread["first_unread_id"] is not None:
            PrivateMessage.objects.filter(
                sender=other,
                recipient=request.user,
                read=False,
            ).update(read=True)

    q = request.GET.get("q", "").strip()
    conversation_filter = request.GET.get("filter", "all")
    if conversation_filter not in {"all", "unread"}:
        conversation_filter = "all"
    conversations = conversation_list(
        request.user,
        q=q,
        unread_only=conversation_filter == "unread",
    )
    context = {
        "other": other,
        "current_user": request.user,
        "thread": thread,
        "conversations": conversations,
        "q": q,
        "filter": conversation_filter,
        "chat_config": _chat_config(request.user, other),
    }
    if before is not None:
        return render_htmx(
            request,
            "blogApp/pages/messages.html",
            "blogApp/partials/chat_messages_page.html",
            context,
        )
    return render_htmx(
        request,
        "blogApp/pages/messages.html",
        "blogApp/partials/chat_thread_response.html",
        context,
    )


@login_required(login_url='login')
@require_POST
def send_private_message_view(request, username):
    other = get_object_or_404(User, username=username, is_active=True)
    body = request.POST.get('body', '').strip()
    if other.pk == request.user.pk or not body or len(body) > 2000:
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse(
                {"ok": False, "error": "Invalid message."},
                status=400,
            )
        if request.htmx and not request.htmx.boosted:
            return render_htmx(
                request,
                "blogApp/pages/messages.html",
                "blogApp/partials/chat_message_error.html",
                {"error": "Message must be 1-2000 characters."},
                status=400,
            )
        messages.error(request, "Message must be 1-2000 characters.")
        return redirect("private-messages", username=other.username)

    pm = PrivateMessage.objects.create(
        sender=request.user,
        recipient=other,
        body=body,
    )
    pm.local_time = timezone.localtime(pm.created).strftime("%H:%M")
    pm.show_avatar = False
    message_event, notification = message_payloads(pm)
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        private_room_name(request.user.pk, other.pk),
        {"type": "private_message", **message_event},
    )
    async_to_sync(channel_layer.group_send)(
        f"user_{other.pk}",
        {"type": "message_notification", "payload": notification},
    )

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({
            'ok': True,
            'id': pm.id,
            'body': pm.body,
            'sender': pm.sender.username,
            'created': pm.created.isoformat(),
        })

    if request.htmx and not request.htmx.boosted:
        return render_htmx(
            request,
            "blogApp/pages/messages.html",
            "blogApp/partials/chat_message_response.html",
            {
                "other": other,
                "message": pm,
                "current_user": request.user,
                "conversations": conversation_list(request.user),
                "chat_config": _chat_config(request.user, other),
            },
        )
    return redirect('private-messages', username=other.username)


# views.py

@login_required(login_url='login')
def inbox(request):
    q = request.GET.get("q", "").strip()
    conversation_filter = request.GET.get("filter", "all")
    if conversation_filter not in {"all", "unread"}:
        conversation_filter = "all"
    context = {
        "other": None,
        "current_user": request.user,
        "conversations": conversation_list(
            request.user,
            q=q,
            unread_only=conversation_filter == "unread",
        ),
        "thread": {
            "messages": [],
            "day_groups": [],
            "has_more": False,
            "first_unread_id": None,
            "oldest_message_id": None,
        },
        "chat_config": _chat_config(request.user),
        "q": q,
        "filter": conversation_filter,
    }
    return render_htmx(
        request,
        "blogApp/pages/messages.html",
        "blogApp/partials/conversation_list.html",
        context,
    )


@login_required(login_url='login')
@require_GET
def people_search_view(request):
    query = request.GET.get("q", "").strip()
    people = User.objects.none()
    if len(query) >= 2:
        people = User.objects.filter(is_active=True).exclude(
            pk=request.user.pk
        ).filter(
            Q(username__icontains=query) | Q(fullname__icontains=query)
        ).order_by("username")[:8]
    return render_htmx(
        request,
        "blogApp/partials/people_results.html",
        "blogApp/partials/people_results.html",
        {"people": people, "q": query},
    )


# TEMPORARY: UI kit for foundation testing (remove in cleanup phase)
def ui_kit_view(request):
    """TEMPORARY: UI kit page for testing foundation components."""
    return render(request, 'blogApp/_uikit.html', {'category_colors': Category.COLOR_CHOICES})