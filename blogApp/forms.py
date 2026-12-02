import re
import unicodedata

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.forms import ModelForm

from .models import Message, Post, User


MAX_POST_IMAGE_SIZE = 8 * 1024 * 1024
MAX_AVATAR_SIZE = 5 * 1024 * 1024
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,40}$")


def validate_username(value):
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValidationError(
            "Use 3-40 ASCII letters, numbers, or underscores."
        )


class UsernameFormMixin:
    def clean_username(self):
        username = self.cleaned_data["username"]
        validate_username(username)
        users = User.objects.filter(username__iexact=username)
        if self.instance.pk:
            users = users.exclude(pk=self.instance.pk)
        if users.exists():
            raise ValidationError("That username is already taken.")
        return username


class EmailLoginForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


class RegistrationForm(UsernameFormMixin, UserCreationForm):
    fullname = forms.CharField(max_length=40, strip=True)
    username = forms.CharField(
        max_length=40,
        min_length=3,
        strip=True,
        validators=[validate_username],
    )
    email = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    class Meta:
        model = User
        fields = ("fullname", "username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email


class AvatarImageField(forms.ImageField):
    def clean(self, data, initial=None):
        image = super().clean(data, initial)
        if isinstance(image, UploadedFile):
            if image.size > MAX_AVATAR_SIZE:
                raise ValidationError("Choose an avatar smaller than 5 MB.")
            if getattr(getattr(image, "image", None), "format", None) not in {
                "PNG",
                "JPEG",
                "WEBP",
            }:
                raise ValidationError("Use a PNG, JPG, or WebP avatar.")
        return image


class ProfileSettingsForm(UsernameFormMixin, ModelForm):
    username = forms.CharField(
        max_length=40,
        min_length=3,
        strip=True,
        validators=[validate_username],
    )
    avatar = AvatarImageField(required=False)
    remove_avatar = forms.BooleanField(required=False)
    bio = forms.CharField(max_length=160, required=False, strip=True)

    class Meta:
        model = User
        fields = ("fullname", "username", "bio", "location", "website", "avatar")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class",
                "input-field w-full rounded-xl bg-black/20 px-3 text-xs outline-none",
            )
        for name in ("fullname", "bio", "location", "website"):
            self.fields[name].widget.attrs["x-model"] = name
        self.fields["fullname"].widget.attrs.update({"autocomplete": "name", "maxlength": "40"})
        self.fields["bio"].widget.attrs.update({"rows": 3, "maxlength": "160"})

    def save(self, commit=True):
        avatar_upload = self.files.get(self.add_prefix("avatar"))
        if self.cleaned_data.get("remove_avatar") and not avatar_upload:
            self.instance.avatar = User._meta.get_field("avatar").default
        return super().save(commit=commit)


class EmailSettingsForm(forms.ModelForm):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    class Meta:
        model = User
        fields = ("email",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs.update(
            {"class": "input-field h-10 w-full rounded-xl bg-black/20 px-3 text-xs outline-none"}
        )

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        users = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if users.exists():
            raise ValidationError("An account with this email already exists.")
        return email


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
