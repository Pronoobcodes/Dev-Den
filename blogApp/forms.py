from django import forms
from django.forms import ModelForm
from .models import Message, Post, User
from django.contrib.auth.forms import UserCreationForm


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('fullname', 'username', 'email', 'bio', 'avatar', 'password1', 'password2')

class CustomUserUpdateForm(ModelForm):
    class Meta:
        model = User
        fields = ('fullname', 'username', 'email', 'bio', 'avatar', 'location', 'website')


class PostForm(ModelForm):
    class Meta:
        model = Post
        fields = ['title', 'description']


class CommentForm(ModelForm):
    body = forms.CharField(
        max_length=2000,
        strip=True,
        widget=forms.Textarea(attrs={"rows": 2, "maxlength": 2000}),
    )

    class Meta:
        model = Message
        fields = ["body"]
