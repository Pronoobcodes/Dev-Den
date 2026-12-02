import re
import unicodedata

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.forms import ModelForm

from .models import Message, Post, User


MAX_POST_IMAGE_SIZE = 8 * 1024 * 1024


class PostImageField(forms.ImageField):
    def clean(self, data, initial=None):
        if isinstance(data, UploadedFile) and data.size > MAX_POST_IMAGE_SIZE:
            raise ValidationError("Choose an image smaller than 8 MB.")
        return super().clean(data, initial)


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('fullname', 'username', 'email', 'bio', 'avatar', 'password1', 'password2')

class CustomUserUpdateForm(ModelForm):
    class Meta:
        model = User
        fields = ('fullname', 'username', 'email', 'bio', 'avatar', 'location', 'website')


class PostForm(ModelForm):
    title = forms.CharField(max_length=120, strip=True)
    description = forms.CharField(strip=True, widget=forms.Textarea)
    category = forms.CharField(max_length=50, strip=True)
    image = PostImageField(required=False)

    class Meta:
        model = Post
        fields = ["title", "description", "image"]

    def clean_category(self):
        category = unicodedata.normalize("NFKC", self.cleaned_data["category"])
        category = re.sub(r"\s+", " ", category).strip()
        if not category:
            raise ValidationError("Choose or enter a category.")
        if len(category) > 50:
            raise ValidationError("Category names must be 50 characters or fewer.")
        return category

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if isinstance(image, UploadedFile):
            image_format = getattr(getattr(image, "image", None), "format", None)
            if image_format not in {"PNG", "JPEG", "WEBP", "GIF"}:
                raise ValidationError("Use a PNG, JPG, WebP, or GIF image.")
        return image


class CommentForm(ModelForm):
    body = forms.CharField(
        max_length=2000,
        strip=True,
        widget=forms.Textarea(attrs={"rows": 2, "maxlength": 2000}),
    )

    class Meta:
        model = Message
        fields = ["body"]
