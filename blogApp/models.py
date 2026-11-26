from django.db import models
from django.contrib.auth.models import AbstractUser
from django.templatetags.static import static
from django.utils import timezone
from django.db.models import Count


class User(AbstractUser):
    fullname = models.CharField(max_length=40, null=True)
    username = models.CharField(max_length=40, unique=True, null=True)
    email = models.EmailField(unique=True, null=True)
    bio = models.TextField(null=True, blank=True)
    avatar = models.ImageField(null=True, default="static/media/images/avatar.svg", upload_to='images/')
    location = models.CharField(max_length=100, blank=True, default="")
    website = models.URLField(blank=True, default="")

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    @property
    def avatar_url(self):
        if self.avatar and str(self.avatar) != "static/media/images/avatar.svg":
            return self.avatar.url
        else:
            return static('media/images/avatar.svg')

    @property
    def display_name(self):
        return self.fullname or self.username or (self.email.split('@')[0] if self.email else 'User')

    @property
    def karma(self):
        result = self.post_set.aggregate(
            upvote_count=Count('upvotes', distinct=True),
            downvote_count=Count('downvotes', distinct=True)
        )
        upvotes = result['upvote_count'] or 0
        downvotes = result['downvote_count'] or 0
        return max(0, upvotes - downvotes)

class Category(models.Model):
    COLOR_CHOICES = [
        ('blue', 'Blue'),
        ('violet', 'Violet'),
        ('emerald', 'Emerald'),
        ('amber', 'Amber'),
        ('rose', 'Rose'),
        ('cyan', 'Cyan'),
        ('pink', 'Pink'),
        ('orange', 'Orange'),
        ('teal', 'Teal'),
        ('lime', 'Lime'),
    ]
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    icon = models.CharField(max_length=40, blank=True, default="hash")
    color = models.CharField(max_length=20, default="blue", choices=COLOR_CHOICES)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Post(models.Model):
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True)
    title = models.CharField(max_length=250)
    description = models.TextField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    image = models.ImageField(upload_to='images/', null=True, blank=True)
    updated = models.DateTimeField(auto_now=True)
    created = models.DateTimeField(auto_now_add=True)
    participants = models.ManyToManyField(User, related_name='participants', blank=True)
    upvotes = models.ManyToManyField(User, related_name='post_upvotes', blank=True)
    downvotes = models.ManyToManyField(User, related_name='post_downvotes', blank=True)
    views = models.PositiveIntegerField(default=0)
    bookmarks = models.ManyToManyField(User, related_name='bookmarked_posts', blank=True)

    @property
    def vote_count(self):
        return self.upvotes.count() - self.downvotes.count()

    @property
    def read_time(self):
        if not self.description:
            return 1
        word_count = len(self.description.split())
        return max(1, round(word_count / 200))

    @property
    def excerpt(self):
        if not self.description:
            return ""
        import re
        text = re.sub(r'<[^>]+>', '', self.description)
        text = text.replace('\n', ' ').strip()
        if len(text) <= 200:
            return text
        return text[:197] + "..."

    class Meta:
        ordering = ['-updated','-created']

    def __str__(self):
        return self.title
    

class Message(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    body = models.TextField()
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    updated = models.DateTimeField(auto_now=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-updated', '-created']

    def __str__(self):
        return self.body[0:50]

    @property
    def is_edited(self):
        from datetime import timedelta
        return (self.updated - self.created) > timedelta(seconds=5)
