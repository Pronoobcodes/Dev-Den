# Frontend Migration Integration Notes

Generated on: 2026-11-25
Branch: frontend-redesign
Checkpoint commit: 9b6d7fa

---

## Git Status

### Current Branch
- Branch: `frontend-redesign` (created from `main`)
- Previous branch: `main`
- Last 5 commits on main:
  - 07e5602 b
  - a149c84 s
  - 2ba5409 fixed default
  - ed592fb better UI
  - 900b293 Merge branch 'main' of https://github.com/Pronoobcodes/Blog2

### .gitignore Coverage
The `.gitignore` file covers:
- ✅ `venv/` (virtual environment)
- ✅ `db.sqlite3` (database)
- ✅ `.env` and environment files
- ✅ `__pycache__/` and Python artifacts
- ✅ `/static` (but not `/staticfiles` - see below)
- ✅ `/media` (user uploads)
- ✅ IDE and OS files

**ISSUE - NOT IGNORED**: `staticfiles/` directory is tracked in git. This is the collectstatic output folder containing hundreds of Django admin files and your own CSS/JS. This should be in `.gitignore` as it's generated, not source.

**Checkpoint commit**: 9b6d7fa (empty commit - no changes to commit because everything was already on main)

---

## Backend Inventory

### Django Apps (INSTALLED_APPS)
From `blogProject/settings.py`:
- `daphne` (ASGI server)
- `channels` (WebSocket support)
- `django.contrib.admin`
- `django.contrib.auth`
- `django.contrib.contenttypes`
- `django.contrib.sessions`
- `django.contrib.messages`
- `django.contrib.staticfiles`
- `blogApp` (main app)
- `chat` (private messaging)

### Models

#### blogApp/models.py

**User (custom user model, AUTH_USER_MODEL = 'blogApp.User')**
- Inherits from AbstractUser
- Fields:
  - `fullname`: CharField(max_length=40, null=True)
  - `username`: CharField(max_length=40, unique=True, null=True)
  - `email`: EmailField(unique=True, null=True) - USERNAME_FIELD
  - `bio`: TextField(null=True, blank=True)
  - `avatar`: ImageField(null=True, default="static/media/images/avatar.svg", upload_to='images/')
- Meta: No explicit ordering
- __str__: None (uses parent's username)
- REQUIRED_FIELDS: ['username']
- Custom property: `avatar_url` (returns avatar URL or default static asset)

**Category**
- Fields:
  - `name`: CharField(max_length=200)
- Meta: No explicit ordering
- __str__: Returns name
- NOTE: Missing fields for new design: description, icon, color, post count (must be computed via aggregation)

**Post**
- Fields:
  - `category`: ForeignKey(Category, on_delete=SET_NULL, null=True) - single category
  - `title`: CharField(max_length=250)
  - `description`: TextField(null=True, blank=True) - this is the body/content
  - `created_by`: ForeignKey(User, on_delete=SET_NULL, null=True)
  - `image`: ImageField(upload_to='images/', null=True, blank=True) - cover image
  - `updated`: DateTimeField(auto_now=True)
  - `created`: DateTimeField(auto_now_add=True)
  - `participants`: ManyToMany(User, related_name='participants', blank=True)
  - `upvotes`: ManyToMany(User, related_name='post_upvotes', blank=True)
  - `downvotes`: ManyToMany(User, related_name='post_downvotes', blank=True)
- Meta: ordering = ['-updated', '-created']
- __str__: Returns title
- Custom property: `vote_count` (upvotes.count() - downvotes.count())
- NOTE: Missing fields for new design: view count, read time, category count (only single category allowed)

**Message (comments on posts)**
- Fields:
  - `user`: ForeignKey(User, on_delete=CASCADE)
  - `body`: TextField
  - `post`: ForeignKey(Post, on_delete=CASCADE)
  - `updated`: DateTimeField(auto_now=True)
  - `created`: DateTimeField(auto_now_add=True)
- Meta: ordering = ['-updated', '-created']
- __str__: Returns body[0:50]
- NOTE: No edited timestamp separate from updated (new design shows "Edited" badge)

#### chat/models.py

**PrivateMessage**
- Fields:
  - `sender`: ForeignKey(User, related_name='private_sent_messages')
  - `recipient`: ForeignKey(User, related_name='private_received_messages')
  - `body`: TextField
  - `read`: BooleanField(default=False)
  - `created`: DateTimeField(auto_now_add=True)
- Meta: ordering = ['created']
- __str__: Returns f"{sender} -> {recipient}: {body[:40]}"
- NOTE: No separate edited timestamp

### URL Configuration (blogApp/urls.py)

| URL Pattern | View Function | Template | @login_required | Returns JSON/AJAX | Form Class |
|-------------|---------------|----------|-----------------|------------------|------------|
| `''` | `home_view` | `blogApp/home.html` | No | No | None |
| `'create-post/'` | `create_post_view` | `blogApp/post_form.html` | Yes | No | PostForm |
| `'update-post/<int:pk>/'` | `update_post_view` | `blogApp/post_form.html` | Yes | No | PostForm |
| `'delete-post/<int:pk>/'` | `delete_post_view` | `blogApp/delete.html` | Yes | No | None |
| `'update-message/<int:pk>/'` | `update_message_view` | `blogApp/post.html` | Yes | No | None |
| `'delete-message/<int:pk>/'` | `delete_message_view` | `blogApp/delete.html` | Yes | No | None |
| `'post/<int:pk>/'` | `post_view` | `blogApp/post.html` | No | No | None |
| `'profile/<int:pk>/'` | `profile_view` | `blogApp/profile.html` | No | No | None |
| `'messages/'` | `inbox` | `blogApp/inbox.html` | Yes | No | None |
| `'messages/<str:username>/'` | `private_messages_view` | `blogApp/private_chat.html` | Yes | No | None |
| `'messages/<str:username>/send/'` | `send_private_message_view` | - | Yes | **Yes (AJAX)** | None |
| `'login/'` | `login_view` | `blogApp/login_register.html` | No | No | None |
| `'logout/'` | `logout_view` | - | No | No | None |
| `'register/'` | `register_view` | `blogApp/login_register.html` | No | No | CustomUserCreationForm |
| `'upvote-post/<int:pk>/'` | `upvote_post_view` | - | Yes | No | None |
| `'update-user/'` | `update_user_view` | `blogApp/update_user.html` | Yes | No | CustomUserUpdateForm |
| `'downvote-post/<int:pk>/'` | `downvote_post_view` | - | Yes | No | None |
| `'categories/'` | `category_page_view` | `blogApp/categories.html` | No | No | None |
| `'activity-page/'` | `activity_page_view` | `blogApp/activity_page.html` | No | No | None |

### Context Variables Passed by Views

**home_view**: `posts`, `categories`, `post_count`, `post_messages`
**post_view**: `post`, `post_messages`, `participants`
**profile_view**: `user`, `posts`, `post_messages`, `categories`
**create_post_view**: `form`, `categories`
**update_post_view**: `form`, `categories`
**update_message_view**: `post`, `post_messages`, `participants`, `edit_message_body`
**update_user_view**: `form`
**category_page_view**: `categories`
**activity_page_view**: `post_messages`
**inbox**: `conversations` (list of dicts with `user`, `last_message`, `last_time`)
**private_messages_view**: `other`, `chat_messages`

### Forms (blogApp/forms.py)

**CustomUserCreationForm**
- Model: User
- Fields: fullname, username, email, bio, avatar, password1, password2

**CustomUserUpdateForm**
- Model: User
- Fields: fullname, username, email, bio, avatar

**PostForm**
- Model: Post
- Fields: title, description
- NOTE: Does NOT include category or image - these are handled manually in views

### Chat App (WebSockets)

**File: chat/consumers.py**

1. **ChatConsumer** (commented out) - for room-based chat (not used)

2. **PrivateChatConsumer** (AsyncWebsocketConsumer)
   - WebSocket URL: `ws/pm/<username>/`
   - Room naming: `pm_<user1>_<user2>` (alphabetically sorted for consistency)
   - Connects: Authenticates user, joins room group
   - Receives: `{message: string}` from client
   - Saves message to database via `save_private_message` (database_sync_to_async)
   - Broadcasts to room group
   - Sends notification to recipient via NotificationConsumer
   - **BUG**: Line 120 imports from wrong location: `from blogApp.models import PrivateMessage` should be `from chat.models import PrivateMessage`

3. **NotificationConsumer** (AsyncWebsocketConsumer)
   - WebSocket URL: `ws/notifications/`
   - Group naming: `user_<user_id>` (unique per user)
   - Receives notifications from PrivateChatConsumer
   - Displays toast alerts

**File: chat/routing.py**
- WebSocket URL patterns:
  - `ws/pm/(?P<username>\w+)/$` → PrivateChatConsumer
  - `ws/notifications/$` → NotificationConsumer

**Current frontend JS (staticfiles/js/private_chat.js):**
- Expects global variable `window.__PRIVATE_CHAT_USERNAME` set by template
- Connects to both WebSocket endpoints
- Sends message via WebSocket if open, falls back to form POST
- Appends new messages to chat DOM
- Alerts on incoming messages (simple alert, not toast)

### Context Processors
- `django.template.context_processors.request`
- `django.contrib.auth.context_processors.auth`
- `django.contrib.messages.context_processors.messages`

### Middleware
- SecurityMiddleware
- WhiteNoiseMiddleware
- SessionMiddleware
- CommonMiddleware
- CsrfViewMiddleware
- AuthenticationMiddleware
- MessageMiddleware
- XFrameOptionsMiddleware

### Template Tags/Filters
- None custom found

### Signals
- None custom found

### Management Commands
- None custom found

---

## Old Frontend Inventory

### Template Directory Structure

**blogApp/templates/blogApp/**
- `main.html` - Base template (extends nothing, includes navbar.html, has {% block content %})
- `navbar.html` - Navigation partial (included in main.html)
- `home.html` - Extends main.html, includes category.html, feed.html, activity.html
- `post.html` - Extends main.html, single post view with comments
- `post_form.html` - Extends main.html, create/edit post
- `profile.html` - Extends main.html, user profile
- `login_register.html` - Extends main.html, login and register (page variable toggles)
- `update_user.html` - Extends main.html, update profile
- `categories.html` - Extends main.html, category listing
- `category.html` - Partial for category pills in home
- `activity_page.html` - Extends main.html, activity feed
- `activity.html` - Partial for activity section in home
- `feed.html` - Partial for post list in home
- `inbox.html` - Extends main.html, message inbox
- `private_chat.html` - Extends main.html, private chat conversation
- `delete.html` - Generic delete confirmation

**Old templates (likely unused):**
- `home_old.html`
- `post_old.html`
- `post_form_old.html`
- `profile_old.html`
- `login_register_old.html`
- `delete_old.html`

### Template Inheritance Tree
```
main.html (base)
├── navbar.html (included)
├── {% block content %}
    ├── home.html
    │   ├── category.html (included)
    │   ├── feed.html (included)
    │   └── activity.html (included)
    ├── post.html
    ├── post_form.html
    ├── profile.html
    ├── login_register.html
    ├── update_user.html
    ├── categories.html
    ├── activity_page.html
    ├── inbox.html
    ├── private_chat.html
    └── delete.html
```

### Static Files (static/ - source directory)

**CSS:**
- `static/css/style.css` - Custom styles (main styles)

**JS:**
- `static/js/script.js` - Dropdown menu, avatar preview, scroll to bottom
- `static/js/private_chat.js` - WebSocket connection for private chat

**Media/Icons:**
- `static/media/icons/` - 18 SVG icons (add, arrow-left, chevron-down, delete, edit, ellipsis, lock, remove, search, sign-out, tools, user-group, user, etc.)

**Media/Images:**
- `static/media/images/avatar.svg` - Default avatar
- `static/media/images/avatar.webp` - Sample avatar
- `static/media/images/favicon.ico` - Favicon
- `static/media/images/logo1.svg` - Logo
- `static/media/images/Wallpaper_*.jpg` - Background wallpapers

### Static Files (staticfiles/ - collectstatic output)
**Should be in .gitignore but is tracked.** Contains:
- Django admin CSS/JS (hundreds of files)
- Copy of your own CSS/JS from static/
- Copy of your media files

### Classification of Old Frontend Assets

**Safe to delete after migration:**
- `static/css/style.css` (replaced by Tailwind CDN)
- `static/js/script.js` (replaced by Alpine.js/HTMX)
- `static/media/icons/*.svg` (replaced by Lucide icons)
- `static/media/images/Wallpaper_*.jpg` (replaced by new design backgrounds)
- `static/media/images/logo1.svg` (replaced by new logo)
- All old templates in blogApp/templates/blogApp/
- staticfiles/ entire directory (should be regenerated)

**Must keep (for now, to be ported):**
- `static/js/private_chat.js` - WebSocket logic needs to be ported to new design
- `static/media/images/avatar.svg` - Default avatar (referenced in User model)
- `static/media/images/favicon.ico` - Favicon
- User-uploaded avatars in media/images/ (production data)

**Unsure:**
- `static/media/images/avatar.webp` - May be a sample or user upload

---

## New Frontend Inventory

### New Frontend Folders (untracked in git)

| Folder | Files | Size | Purpose |
|--------|-------|------|---------|
| `base/` | base.html | 32,699 bytes | Shared layout base template |
| `index/` | index.html | 65,153 bytes | Home page |
| `post_detail/` | post_detail.html | 51,415 bytes | Single post view |
| `post_form (1)/` | post_form.html | 40,204 bytes | Create/edit post form |
| `profile/` | profile.html | 46,575 bytes | User profile |
| `messages/` | messages.html | 39,799 bytes | Inbox / private messages |
| `categories/` | categories.html | 38,038 bytes | Category listing |
| `activity_page/` | activity_page.html | 43,971 bytes | Activity feed |
| `auth/` | auth.html | 32,946 bytes | Login / register |
| `update_user/` | update_user.html | 41,371 bytes | Update profile |

**NOTE**: Folder `post_form (1)` has "(1)" suffix. There is no plain `post_form` folder. This appears to be the only post_form folder.

### Output Format
All new frontend files are **plain HTML** using:
- Tailwind CSS via CDN (`https://cdn.tailwindcss.com`)
- Alpine.js via CDN (`https://unpkg.com/alpinejs@3.x.x/dist/cdn.min.js`)
- Alpine plugins: collapse, intersect, focus
- HTMX via CDN (`https://unpkg.com/htmx.org@2.0.4`)
- Lucide icons via CDN (`https://unpkg.com/lucide@latest`)

No package.json, no .tsx/.jsx, no Next.js structure. These are standalone HTML files ready for Django template integration.

### Django Comment Markers
Files contain `<!-- DJANGO: ... -->` comments indicating where Django template tags should be inserted. Examples:
- `<!-- DJANGO: {% load static %} -->`
- `<!-- DJANGO: hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}' -->`
- `<!-- DJANGO: {% block title %}DevBlog{% endblock %} -->`
- `<!-- DJANGO: {% if request.user.is_authenticated %} ... {% else %} ... {% endif %} -->`

Partial markers: `<!-- PARTIAL: partials/navbar.html -->` (these are inline in the HTML, not separate files yet)

### base.html
This is a complete base template with:
- Tailwind config in `<script>`
- Alpine.js store for toasts and confirm modals
- Global Alpine.js `shell()` component
- Navbar, search modal, toasts, confirm modal, footer included inline
- `{% block content %}` placeholder for page content
- `{% block title %}` placeholder

This should replace `blogApp/templates/blogApp/main.html`.

### Page-to-View Mapping

| New Folder | Main File | Django URL Name | Django View | Notes |
|------------|-----------|-----------------|-------------|-------|
| `index/` | index.html | `home` | `home_view` | Replaces home.html |
| `post_detail/` | post_detail.html | `post` | `post_view` | Replaces post.html |
| `post_form (1)/` | post_form.html | `create-post`, `update-post` | `create_post_view`, `update_post_view` | Replaces post_form.html |
| `profile/` | profile.html | `profile` | `profile_view` | Replaces profile.html |
| `messages/` | messages.html | `inbox`, `private-messages` | `inbox`, `private_messages_view` | Combines inbox + chat |
| `categories/` | categories.html | `categories` | `category_page_view` | Replaces categories.html |
| `activity_page/` | activity_page.html | `activity-page` | `activity_page_view` | Replaces activity_page.html |
| `auth/` | auth.html | `login`, `register` | `login_view`, `register_view` | Combines login + register |
| `update_user/` | update_user.html | `update-user` | `update_user_view` | Replaces update_user.html |

### Missing Pages
All required pages are present. No missing pages identified.

---

## Configuration

### TEMPLATES (blogProject/settings.py)
- DIRS: `[]` (empty - relies on app_dirs)
- APP_DIRS: `True`
- Context processors:
  - `django.template.context_processors.request`
  - `django.contrib.auth.context_processors.auth`
  - `django.contrib.messages.context_processors.messages`

### Static Files
- STATIC_URL: `'static/'`
- STATICFILES_DIRS: `[BASE_DIR / 'static']`
- STATIC_ROOT: `BASE_DIR / 'staticfiles'`
- STATICFILES_STORAGE: `'whitenoise.storage.CompressedManifestStaticFilesStorage'`

### Media Files
- MEDIA_URL: `'media/'`
- MEDIA_ROOT: `BASE_DIR / 'media/'`

### ASGI/WSGI
- ASGI_APPLICATION: `'blogProject.asgi.application'`
- WSGI_APPLICATION: `'blogProject.wsgi.application'`

### Channels
- CHANNEL_LAYERS: `{'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}`
- Uses in-memory channel layer (for development only, not production)

### Auth
- AUTH_USER_MODEL: `'blogApp.User'`
- AUTHENTICATION_BACKENDS:
  - `'blogApp.backends.EmailBackend'` (custom email-based auth)
  - `'django.contrib.auth.backends.ModelBackend'`
- LOGIN_URL: Not set (defaults to '/accounts/login/')
- LOGIN_REDIRECT_URL: `'/'`
- LOGOUT_REDIRECT_URL: `'/'`

### Other Settings
- ALLOWED_HOSTS: `['127.0.0.1', 'localhost', '.onrender.com']`
- DEBUG: `os.environ.get('DJANGO_DEBUG', 'True') == 'True'`
- MIDDLEWARE: Listed above (includes whitenoise)
- CSRF_COOKIE_SECURE: `True`
- SESSION_COOKIE_SECURE: `True`
- CSRF_COOKIE_SAMESITE: `"Lax"`
- SESSION_COOKIE_SAMESITE: `"Lax"`

### Requirements.txt Analysis
From requirements.txt (UTF-16 encoded, decoded):
- ✅ Django 6.0
- ✅ daphne 4.2.1
- ✅ channels 4.3.2
- ✅ django-htmx 1.23.2
- ✅ whitenoise 6.11.0
- ✅ Pillow 12.0.0 (for ImageField)
- ✅ Other dependencies: asgiref, attrs, autobahn, Automat, cbor2, cffi, constantly, cryptography, django-allauth, django-browser-reload, django-cleanup, hyperlink, idna, Incremental, msgpack, packaging, py-ubjson, pyasn1, pyasn1_modules, pycparser, pyOpenSSL, service-identity, sqlparse, Twisted, txaio, typing_extensions, tzdata, ujson, zope.interface

---

## Runserver Crash Diagnosis

### Error Traceback
```
Exception in thread django-main-thread:
  File "daphne\management\commands\runserver.py", line 29, in get_default_application
    module = importlib.import_module(path)
  ...
  File "blogProject\asgi.py", line 19, in <module>
    django_asgi_app = get_asgi_application()
  ...
  File "django\core\handlers\asgi.py", line 153, in __init__
    self.load_middleware(is_async=True)
  ...
  ModuleNotFoundError: No module named 'whitenoise'
```

### Root Cause
The virtual environment is not activated or does not have the required packages installed. The error occurs when Django tries to load the whitenoise middleware but cannot find the whitenoise module.

**File responsible**: `blogProject/settings.py` line 58 (`'whitenoise.middleware.WhiteNoiseMiddleware'`)

**Underlying issue**: The venv was not properly activated when running `py manage.py runserver`. The `py` command uses the system Python (Python 3.14), not the venv Python.

### Minimal Fix
1. Activate the virtual environment: `venv\Scripts\activate` (PowerShell) or `source venv/bin/activate` (bash)
2. Ensure whitenoise is installed: `pip install whitenoise` (should already be in requirements.txt)
3. Run server: `python manage.py runserver`

### Additional Checks
- `py manage.py check`: **Passed** (no issues)
- `py manage.py makemigrations --check --dry-run`: **Passed** (no changes detected)

---

## Gap Analysis

### Post Model
**New design expects:**
- ✅ title (exists)
- ✅ body/content (exists as `description`)
- ⚠️ categories (single category only via ForeignKey, new design shows multiple tags)
- ✅ cover image (exists as `image`)
- ✅ created/updated timestamps (exist)
- ❌ view count (missing)
- ✅ vote score (computed via `vote_count` property)

**Required changes:**
- Add `views` field (IntegerField, default=0) to Post model
- Either (a) keep single category, or (b) change to ManyToMany for multiple categories

### Comments (Message model)
**New design expects:**
- ✅ author (exists as `user`)
- ✅ created timestamp (exists)
- ⚠️ edited timestamp (only `updated` field, no separate edited_at)

**Required changes:**
- None required (can use `updated != created` to detect edits, or add `edited_at` field for clarity)

### Votes
**New design expects:**
- ✅ who voted (exists via ManyToMany)
- ⚠️ when voted (ManyToMany does not store timestamp)

**Required changes:**
- If timestamp needed: Create separate Vote model with timestamp, or use Django's through model with timestamp

### Category Model
**New design expects:**
- ✅ name (exists)
- ❌ description (missing)
- ❌ icon (missing)
- ❌ color (missing)
- ❌ post count (missing - must be computed via aggregation)

**Required changes:**
- Add `description` TextField
- Add `icon` CharField (emoji or icon name)
- Add `color` CharField (hex code or Tailwind class)
- Post count can be computed: `Category.objects.annotate(post_count=Count('post'))`

### User Profile
**New design expects:**
- ✅ avatar (exists)
- ✅ bio (exists)
- ❌ location (missing)
- ❌ website (missing)
- ✅ join date (exists as `date_joined` from AbstractUser)
- ❌ karma (missing)

**Required changes:**
- Add `location` CharField
- Add `website` URLField
- Add `karma` IntegerField (compute from upvotes received on posts)

### Private Messages
**New design expects:**
- ✅ sender (exists)
- ✅ receiver (exists as `recipient`)
- ✅ created timestamp (exists)
- ✅ is_read flag (exists as `read`)

**Required changes:**
- None required

### Activity Feed
**New design expects:**
- Activity log model OR assembly from posts, comments, votes, new users

**Current state:**
- `activity_page_view` simply lists all Message objects
- No dedicated Activity model

**Required changes:**
- Either (a) create Activity model with type, actor, target, timestamp, or (b) compose feed from existing models in view

### Bookmarks
**New design expects:**
- Bookmark button on posts

**Current state:**
- No bookmark model or relationship

**Required changes:**
- Add ManyToMany `bookmarks` to Post model, or create separate Bookmark model

---

## Risks

1. **staticfiles/ tracked in git** - Large directory (hundreds of Django admin files) should be in .gitignore. Will bloat repository and cause merge conflicts.

2. **Wrong import in chat/consumers.py** - Line 120: `from blogApp.models import PrivateMessage` should be `from chat.models import PrivateMessage`. This will cause runtime errors when WebSocket messages are sent.

3. **Python 3.14 compatibility** - Django 6.0 with Python 3.14 is very new. Some third-party packages may not be fully tested. Whitenoise and channels appear to work but monitor for issues.

4. **In-memory channel layer** - `CHANNEL_LAYERS` uses `InMemoryChannelLayer` which is not suitable for production. Will need Redis or similar for deployment.

5. **Missing model fields** - Several features in new design (view count, karma, category description/icon/color, location, website, bookmarks) are missing from models. Will require migrations.

6. **Single category vs multiple** - Post has single category ForeignKey, but new design shows multiple category tags. Decide whether to change to ManyToMany or redesign new frontend.

7. **WebSocket integration** - Current private_chat.js expects `window.__PRIVATE_CHAT_USERNAME` global variable. New design uses Alpine.js, will need to adapt WebSocket connection logic.

8. **Vote timestamps** - If audit trail needed for votes, current ManyToMany doesn't store when votes were cast.

9. **Template inheritance changes** - New design uses base.html as shared layout. Old design uses main.html. Need to migrate all templates or create new template structure.

10. **Static asset paths** - New design uses CDN for everything (Tailwind, Alpine, HTMX, Lucide). Old design uses local static files. Need to ensure {% load static %} is correctly placed for favicon, default avatar, etc.

---

## Recommended Order of Work

1. **Fix immediate blockers**
   - Fix .gitignore to exclude staticfiles/
   - Fix chat/consumers.py import (line 120)
   - Test runserver with activated venv

2. **Database schema updates**
   - Add missing fields to models (views, category description/icon/color, User location/website/karma, bookmarks)
   - Create migrations
   - Run migrations

3. **Template structure setup**
   - Copy base/base.html to blogApp/templates/blogApp/base.html
   - Replace main.html inheritance with base.html
   - Add Django template tags to base.html (load static, csrf_token, block content, etc.)

4. **Page-by-page migration**
   - Start with simpler pages: categories, activity_page, update_user
   - Then auth (login/register combined)
   - Then profile
   - Then index (home)
   - Then post_detail (most complex with comments, voting, bookmarks)
   - Then post_form (create/edit)
   - Then messages (inbox + private chat with WebSocket)

5. **WebSocket integration**
   - Port private_chat.js logic to Alpine.js component
   - Ensure window.__PRIVATE_CHAT_USERNAME is set in template
   - Test private messaging with new design

6. **HTMX integration**
   - Add django-htmx to templates (already installed)
   - Ensure hx-headers CSRF token is set on body
   - Test search, voting, bookmarking via HTMX

7. **Testing and cleanup**
   - Test all user flows
   - Delete old static files (CSS, JS, icons)
   - Delete old templates
   - Run collectstatic to regenerate staticfiles/
   - Remove staticfiles/ from git tracking

8. **Production readiness**
   - Replace InMemoryChannelLayer with Redis
   - Configure ALLOWED_HOSTS for production domain
   - Set DEBUG=False in production
   - Review cookie security settings (currently set to secure in development)

---

## Foundation Completed (2026-12-02)

### Completed
- Converted the V0 base shell to `blogApp/templates/blogApp/base.html`, with Django template blocks, route data, CSRF headers, static assets, Django-message toasts, and shared partials.
- Restored the V0 navbar interactions, recent-search palette, footer accordion, persistent toast container, confirm modal, scroll progress, and back-to-top button.
- Added the remaining V0 shared styles and global Alpine/HTMX/WebSocket behavior to `static/css/app.css` and `static/js/app.js`.
- Kept the UI-kit route DEBUG-only and repaired its category-class rendering.
- Added focused navbar logout-form and search-form tests.

### Reworked from the earlier foundation draft
- Rebuilt the navbar and search modal from the formatted V0 source to restore the active pill, mobile navigation, account header, keyboard search, and static suggestions.
- Rebuilt the footer, toast, confirmation, and scroll-helper partials to match V0 behavior and classes.
- Replaced the draft base layout and shared JS/CSS with a V0-derived shell rather than keeping the earlier simplified implementation.

---

## Migration Complete (2026-12-05)

### Cleanup Summary
- **Removed 23 legacy templates**: `main.html`, `navbar.html`, `home.html`, `home_old.html`, `post.html`, `post_old.html`, `post_form.html`, `post_form_old.html`, `profile.html`, `profile_old.html`, `login_register.html`, `login_register_old.html`, `update_user.html`, `categories.html`, `category.html`, `activity_page.html`, `activity.html`, `feed.html`, `inbox.html`, `private_chat.html`, `delete.html`, `delete_old.html`, `_uikit.html`.
- **Removed 22 legacy static files**: `static/css/style.css`, `static/js/script.js`, `static/js/private_chat.js`, `static/media/icons/*.svg` (16 files), `static/media/images/Wallpaper_*.jpg` (2 files), `static/media/images/logo1.svg`. (`avatar.webp` was kept pending DB check.)
- **Removed temporary tooling & dead code**: `blogApp/management/commands/seed_demo.py`, `ui_kit_view` and `_ui-kit/` URL, `CustomUserCreationForm`, `CustomUserUpdateForm`, and GET fallbacks on `upvote-post`, `downvote-post`, `toggle-bookmark`, `delete-post`, `delete-message`, and `logout`.

### Rollback
- Git tag: `pre-cleanup` (at commit `45a972c`)
- Backup archive: `C:\Users\Administrator\Documents\Projects\Blog2_backup_precleanup_20261205_0941.zip` (2.84 MB)

### Production Readiness (Not Changed)
- `CHANNEL_LAYERS` uses `InMemoryChannelLayer` (replace with Redis in production).
- `DEBUG` defaults to `True` and `SECRET_KEY` falls back to `'dev-secret-key'`.
- `MEDIA_URL` is only served by Django when `DEBUG=True`.

---

## UI Fixes (2026-12-06)
- **Profile header** (`profile_page.html`): Replaced absolute avatar positioning and square `.gradient-border` wrapper with a flex/stack layout (`-mt-12 md:-mt-16`) and circular `ring-4` directly on the `<img>` so the avatar never overlaps the display name.
- **Markdown toolbar** (`pages/post_form.html`): Removed `sticky top-20 z-10` from the editor toolbar so it stays in normal flow above the textarea.
- **Save draft button** (`pages/post_form.html`): Removed the misleading "Save draft" button; local autosave status remains.
- **Image size limit** (`validators.py`, `forms.py`, `blog_extras.py`, `pages/post_form.html`): Consolidated on `MAX_IMAGE_MB = 5` in `blogApp/validators.py` and `{% max_image_mb %}` in templates.


- `manage.py check`: passed.
- `makemigrations --check --dry-run`: no changes detected.
- `showmigrations blogApp`: all migrations through `0011_set_category_defaults` applied.
- `manage.py test`: 32 tests ran; 4 skipped and the remaining tests passed.
- `collectstatic --noinput --dry-run`: passed; 5 files would be copied and 155 are unchanged. No real collection was run.
- Browser: `/_ui-kit/` returned HTTP 200; toast and confirmation controls worked; the search form submitted Enter to `/?q=testsearch`.
- The formatted V0 base matched its source: 216 tags across 31 tag types, element attributes, class strings, text, and 11 inline script/style blocks (whitespace-normalized) matched.
- The V0 style block comparison found no missing declarations in `app.css`.

### Housekeeping findings
- `blogProject/settings.py` had one pending line adding `blogApp.context_processors.global_context`; it was committed as `fix: settings follow-ups`. The requested LOGIN_URL, DEBUG-dependent secure cookies, STORAGES, `django_htmx`, and HtmxMiddleware settings are present.
- `db.sqlite3` remains tracked and modified locally; it was not staged or committed. History contains database changes, including in the `deployment` commit, but no `render.yaml`, `build.sh`, or `Procfile` history was found and README only documents local setup. There is no evidence here that deployment uses the committed database; decide whether to untrack it separately.
- Both backup archives are valid ZIPs with 48 entries and top-level `static` and `templates`, but neither contains `media/`, `blogApp/templates/`, or `db.sqlite3`. `Blog2_backup_.zip` is incomplete, not corrupt.
- `.agents/rules/blog2.md` is already at the repository root; no `blogApp/.agents` directory exists. The rules remain uncommitted.
- `docs/foundation_spec.md` was not present; implementation followed the explicit task checklist and `docs/foundation_status.md`.

### Remaining migration work
This foundation milestone does not migrate the individual V0 content pages or address the separate production-readiness items above.

---

## Pages 1: Home, Categories, Activity migrated

### Files created or changed
- Added `blogApp/queries.py` for annotated card querysets and `blogApp/activity.py` for merged post/comment/member activity events.
- Replaced Home, Categories, and Activity view output with `blogApp/pages/home.html`, `categories.html`, and `activity.html`.
- Added shared card, vote, bookmark, feed, search, category, sidebar, and activity partials under `blogApp/templates/blogApp/partials/`.
- Added `toggle-bookmark/<int:pk>/` as `toggle-bookmark` and `search/suggest/` as `search-suggest`.
- Added `blogApp/test_home_categories_activity.py`.
- Created temporary formatted copies at `frontend_src/v0/<page>/<page>.formatted.html`; original V0 sources were restored unchanged.

### Filter and sort semantics
- Home supports combinable `q`, category `id`, `sort=newest|top|discussed|trending`, `time=today|week|month|all`, `author=username`, and `page`, with 10 cards per page.
- Category sorting uses `posts`, `active` (7-day activity), `alpha`, or `newest`; `q` matches name/description, `view` switches grid/list, and `selected` selects the preview.
- Activity supports `type=all|posts|comments|members`, `scope=everyone|mine`, `range=today|week|month|all`, `q`, and paginated 20-event pages. Anonymous `mine` is ignored with a notice.

### Removed V0 elements
- Removed fake post vote totals, sample members, follow/member controls, vote-only activity, private-message activity, vote/grouped events, and static "Say hi" extras.
- Category Follow buttons and member counts were removed because no follow model or real member count is available.
- Post body HTML, V0 Key Takeaways, classic duplicate pagination, and fake category sparkline data were removed.

---

## Migration Complete (2026-12-05)

### Cleanup Summary
- **Removed 23 legacy templates**: `main.html`, `navbar.html`, `home.html`, `home_old.html`, `post.html`, `post_old.html`, `post_form.html`, `post_form_old.html`, `profile.html`, `profile_old.html`, `login_register.html`, `login_register_old.html`, `update_user.html`, `categories.html`, `category.html`, `activity_page.html`, `activity.html`, `feed.html`, `inbox.html`, `private_chat.html`, `delete.html`, `delete_old.html`, `_uikit.html`.
- **Removed 22 legacy static files**: `static/css/style.css`, `static/js/script.js`, `static/js/private_chat.js`, `static/media/icons/*.svg` (16 files), `static/media/images/Wallpaper_*.jpg` (2 files), `static/media/images/logo1.svg`. (`avatar.webp` was kept pending DB check.)
- **Removed temporary tooling & dead code**: `blogApp/management/commands/seed_demo.py`, `ui_kit_view` and `_ui-kit/` URL, `CustomUserCreationForm`, `CustomUserUpdateForm`, and GET fallbacks on `upvote-post`, `downvote-post`, `toggle-bookmark`, `delete-post`, `delete-message`, and `logout`.

### Rollback
- Git tag: `pre-cleanup` (at commit `45a972c`)
- Backup archive: `C:\Users\Administrator\Documents\Projects\Blog2_backup_precleanup_20261205_0941.zip` (2.84 MB)

### Production Readiness (Not Changed)
- `CHANNEL_LAYERS` uses `InMemoryChannelLayer` (replace with Redis in production).
- `DEBUG` defaults to `True` and `SECRET_KEY` falls back to `'dev-secret-key'`.
- `MEDIA_URL` is only served by Django when `DEBUG=True`.

---

## UI Fixes (2026-12-06)
- **Profile header** (`profile_page.html`): Replaced absolute avatar positioning and square `.gradient-border` wrapper with a flex/stack layout (`-mt-12 md:-mt-16`) and circular `ring-4` directly on the `<img>` so the avatar never overlaps the display name.
- **Markdown toolbar** (`pages/post_form.html`): Removed `sticky top-20 z-10` from the editor toolbar so it stays in normal flow above the textarea.
- **Save draft button** (`pages/post_form.html`): Removed the misleading "Save draft" button; local autosave status remains.
- **Image size limit** (`validators.py`, `forms.py`, `blog_extras.py`, `pages/post_form.html`): Consolidated on `MAX_IMAGE_MB = 5` in `blogApp/validators.py` and `{% max_image_mb %}` in templates.


- Backup: `C:\Users\Administrator\Documents\Projects\Blog2_backup_full_20261202_1012.zip` (2.58 MB) contains a consistent database copy plus `media`, `static`, `blogApp/templates`, `frontend_src`, and `docs`.
- `manage.py check`, `makemigrations --check --dry-run`, migration tests, full test suite (42 tests, 4 skipped), and collectstatic dry-run passed.
- Desktop and mobile browser rendering was checked for Home, Categories, and Activity. The search palette now returns 5 real post matches and supports arrow/Enter navigation.
- Screenshots: [home-mobile.png](/c:/Users/Administrator/Documents/Projects/Blog2/home-mobile.png), [search-palette.png](/c:/Users/Administrator/Documents/Projects/Blog2/search-palette.png).

### Known limitations and TODOs
- Tailwind CDN and Lucide CDN emit a 404/CDN warning in browser console where external resources are unavailable; production should use local compiled assets.
- V0 category sparkline is omitted because no safe grouped per-category 7-day series could be retained with a single grouped query.
- The temporary `seed_demo` command remains for browser verification and must be removed in cleanup.
- Vote views still accept GET for legacy compatibility; remove GET support in cleanup.

---

## Follow-up: Navbar active state and V0 conversion rules

### Changes
- The shared navbar now marks Home, Categories, Activity, or Messages from the exact route name; desktop and mobile links expose matching `aria-current="page"` states. Unmapped routes stay inactive.
- The sliding pill measures the server-marked desktop link on startup, resize, and HTMX boosted navigation. Mixed-case HTMX events are handled with Alpine's `.camel` modifier, and private-message path matching excludes other `/messages/...` endpoints.
- Shared scripts now load from `<head>` rather than being re-executed with boosted body content. Alpine's mutation observer initializes swapped markup; explicit `initTree` was removed after it duplicated the footer's `x-for` sections.
- Categories and Activity use server-backed filters and page data. Category previews load through HTMX and close with Escape or the close button. The activity poll uses the Pause button's `aria-pressed` state.
- Added the requested category color-variable palette and activity event colors, server-rendered event staggering, and missing page styles/animation definitions. Home, Categories, and Activity templates contain no v0 standalone shell, remote image references, or demo-only client data.

---

## Migration Complete (2026-12-05)

### Cleanup Summary
- **Removed 23 legacy templates**: `main.html`, `navbar.html`, `home.html`, `home_old.html`, `post.html`, `post_old.html`, `post_form.html`, `post_form_old.html`, `profile.html`, `profile_old.html`, `login_register.html`, `login_register_old.html`, `update_user.html`, `categories.html`, `category.html`, `activity_page.html`, `activity.html`, `feed.html`, `inbox.html`, `private_chat.html`, `delete.html`, `delete_old.html`, `_uikit.html`.
- **Removed 22 legacy static files**: `static/css/style.css`, `static/js/script.js`, `static/js/private_chat.js`, `static/media/icons/*.svg` (16 files), `static/media/images/Wallpaper_*.jpg` (2 files), `static/media/images/logo1.svg`. (`avatar.webp` was kept pending DB check.)
- **Removed temporary tooling & dead code**: `blogApp/management/commands/seed_demo.py`, `ui_kit_view` and `_ui-kit/` URL, `CustomUserCreationForm`, `CustomUserUpdateForm`, and GET fallbacks on `upvote-post`, `downvote-post`, `toggle-bookmark`, `delete-post`, `delete-message`, and `logout`.

### Rollback
- Git tag: `pre-cleanup` (at commit `45a972c`)
- Backup archive: `C:\Users\Administrator\Documents\Projects\Blog2_backup_precleanup_20261205_0941.zip` (2.84 MB)

### Production Readiness (Not Changed)
- `CHANNEL_LAYERS` uses `InMemoryChannelLayer` (replace with Redis in production).
- `DEBUG` defaults to `True` and `SECRET_KEY` falls back to `'dev-secret-key'`.
- `MEDIA_URL` is only served by Django when `DEBUG=True`.

---

## UI Fixes (2026-12-06)
- **Profile header** (`profile_page.html`): Replaced absolute avatar positioning and square `.gradient-border` wrapper with a flex/stack layout (`-mt-12 md:-mt-16`) and circular `ring-4` directly on the `<img>` so the avatar never overlaps the display name.
- **Markdown toolbar** (`pages/post_form.html`): Removed `sticky top-20 z-10` from the editor toolbar so it stays in normal flow above the textarea.
- **Save draft button** (`pages/post_form.html`): Removed the misleading "Save draft" button; local autosave status remains.
- **Image size limit** (`validators.py`, `forms.py`, `blog_extras.py`, `pages/post_form.html`): Consolidated on `MAX_IMAGE_MB = 5` in `blogApp/validators.py` and `{% max_image_mb %}` in templates.


- Added navbar route tests covering Home, Categories, Activity, Inbox, private messages, and unmapped routes; added coverage for all ten category color-variable values.
- Targeted tests: 13 passed. Full suite: 45 passed, 4 skipped. `manage.py check` and `git diff --check` passed.
- Browser verification: Home, Categories, and Activity checked at desktop and mobile widths. The active pill matched the active link after boosted navigation and resize; mobile active links matched; category preview opened and cleared on Escape; Activity Pause set `aria-pressed="true"`.

---

## Pages 2: Post Detail and Create/Edit Post migrated (2026-12-02)

### Markdown foundation
- Added `blogApp/markup.py` for shared Markdown rendering, heading TOC extraction, safe excerpts, and optional code-copy controls.
- Raw HTML is escaped before rendering, then sanitized with `nh3`. Links are limited to HTTP(S)/mailto, images to HTTP(S) or configured media paths, and code classes to language identifiers.
- Pinned `Markdown==3.11.4` and `nh3==0.3.8` in `requirements.txt`.

### Post detail and comments
- Migrated the detail route to `blogApp/templates/blogApp/pages/post_detail.html`, with real post/category/author data, TOC, sanitized body, post actions, insights, related posts, and the shared base shell.
- Comment creation requires authentication and non-empty validated content. Comment sorting/pagination and edit/delete responses use server-rendered HTMX partials.
- Full and boosted detail GETs increment the view count; comment-page partial requests do not.
- Added share and delete-confirmation interactions. The page component is initialized through `postDetail()` so it parses and initializes on both normal and boosted navigation.

### Create/edit form
- Migrated create and update to `blogApp/templates/blogApp/pages/post_form.html`; the old templates remain untouched until the cleanup phase.
- The form accepts one category (the model has a single category FK), normalizes whitespace/Unicode, reuses names case-insensitively without overwriting existing category metadata, and creates a category when needed.
- Image upload is limited to 8 MB and PNG/JPEG/WebP/GIF content. Edit keeps the existing image unless the user replaces or clears it. Ownership is required for edits.
- Added authenticated POST preview endpoint `post-preview/`; Markdown preview is rendered and sanitized on the server. Browser-local drafts cover title/body/category only; image data is not stored in local storage.
- Create/update redirect to the saved post. Page CSS is in `static/css/app.css`; the shared navbar, footer, toast/confirm UI, search, progress, and back-to-top remain provided by `base.html`.

---

## Migration Complete (2026-12-05)

### Cleanup Summary
- **Removed 23 legacy templates**: `main.html`, `navbar.html`, `home.html`, `home_old.html`, `post.html`, `post_old.html`, `post_form.html`, `post_form_old.html`, `profile.html`, `profile_old.html`, `login_register.html`, `login_register_old.html`, `update_user.html`, `categories.html`, `category.html`, `activity_page.html`, `activity.html`, `feed.html`, `inbox.html`, `private_chat.html`, `delete.html`, `delete_old.html`, `_uikit.html`.
- **Removed 22 legacy static files**: `static/css/style.css`, `static/js/script.js`, `static/js/private_chat.js`, `static/media/icons/*.svg` (16 files), `static/media/images/Wallpaper_*.jpg` (2 files), `static/media/images/logo1.svg`. (`avatar.webp` was kept pending DB check.)
- **Removed temporary tooling & dead code**: `blogApp/management/commands/seed_demo.py`, `ui_kit_view` and `_ui-kit/` URL, `CustomUserCreationForm`, `CustomUserUpdateForm`, and GET fallbacks on `upvote-post`, `downvote-post`, `toggle-bookmark`, `delete-post`, `delete-message`, and `logout`.

### Rollback
- Git tag: `pre-cleanup` (at commit `45a972c`)
- Backup archive: `C:\Users\Administrator\Documents\Projects\Blog2_backup_precleanup_20261205_0941.zip` (2.84 MB)

### Production Readiness (Not Changed)
- `CHANNEL_LAYERS` uses `InMemoryChannelLayer` (replace with Redis in production).
- `DEBUG` defaults to `True` and `SECRET_KEY` falls back to `'dev-secret-key'`.
- `MEDIA_URL` is only served by Django when `DEBUG=True`.

---

## UI Fixes (2026-12-06)
- **Profile header** (`profile_page.html`): Replaced absolute avatar positioning and square `.gradient-border` wrapper with a flex/stack layout (`-mt-12 md:-mt-16`) and circular `ring-4` directly on the `<img>` so the avatar never overlaps the display name.
- **Markdown toolbar** (`pages/post_form.html`): Removed `sticky top-20 z-10` from the editor toolbar so it stays in normal flow above the textarea.
- **Save draft button** (`pages/post_form.html`): Removed the misleading "Save draft" button; local autosave status remains.
- **Image size limit** (`validators.py`, `forms.py`, `blog_extras.py`, `pages/post_form.html`): Consolidated on `MAX_IMAGE_MB = 5` in `blogApp/validators.py` and `{% max_image_mb %}` in templates.


- Added focused form, upload, create/update, preview-security, detail/comment, and code-copy tests.
- Targeted runs: Post Form 8 passed; Post Detail 6 passed; Markdown 7 passed. Full suite: 66 passed, 4 skipped. `manage.py check` and `git diff --check` passed.
- Browser checked editor and detail at desktop and mobile widths. The editor preview updated through HTMX, unsafe HTML displayed as text, the mobile Write/Preview tabs worked, and boosted navigation reinitialized editor/detail Alpine state and the detail share action.
- Browser console still reports the existing Tailwind CDN production warning and missing-resource 404s; no new application runtime error remained after fixing the detail initializer.

### Remaining migration work
- The legacy `post.html` and `post_form.html` templates are intentionally retained until the final cleanup phase.
- Profile, inbox/private messages, authentication, and profile-update pages remain for subsequent migration phases.
- Existing project cleanup items remain: the temporary `seed_demo` command, old frontend assets/templates, and the tracked `staticfiles/` output. Do not remove them before the cleanup phase.

## Pages 3: Authentication and Profile migrated (2026-12-02)

### Changes
- Added shared V0-derived login/register pages with email login, server-side validation, case-insensitive email lookup, username availability checks, and POST-only logout.
- Added profile tabs for posts, comments, upvotes, bookmarks, and activity, with owner-only tabs, server pagination, profile statistics, and a real 12-week contribution heatmap.
- Added account settings for profile details, avatar upload/removal, email updates, and password changes while preserving the logged-in session.
- Enabled `django-cleanup` for replaced uploaded avatars; the default static avatar and files outside the media root are protected.
- Kept the legacy profile and update-user templates intact; new pages use `profile_page.html` and `update_user_page.html`.

---

## Migration Complete (2026-12-05)

### Cleanup Summary
- **Removed 23 legacy templates**: `main.html`, `navbar.html`, `home.html`, `home_old.html`, `post.html`, `post_old.html`, `post_form.html`, `post_form_old.html`, `profile.html`, `profile_old.html`, `login_register.html`, `login_register_old.html`, `update_user.html`, `categories.html`, `category.html`, `activity_page.html`, `activity.html`, `feed.html`, `inbox.html`, `private_chat.html`, `delete.html`, `delete_old.html`, `_uikit.html`.
- **Removed 22 legacy static files**: `static/css/style.css`, `static/js/script.js`, `static/js/private_chat.js`, `static/media/icons/*.svg` (16 files), `static/media/images/Wallpaper_*.jpg` (2 files), `static/media/images/logo1.svg`. (`avatar.webp` was kept pending DB check.)
- **Removed temporary tooling & dead code**: `blogApp/management/commands/seed_demo.py`, `ui_kit_view` and `_ui-kit/` URL, `CustomUserCreationForm`, `CustomUserUpdateForm`, and GET fallbacks on `upvote-post`, `downvote-post`, `toggle-bookmark`, `delete-post`, `delete-message`, and `logout`.

### Rollback
- Git tag: `pre-cleanup` (at commit `45a972c`)
- Backup archive: `C:\Users\Administrator\Documents\Projects\Blog2_backup_precleanup_20261205_0941.zip` (2.84 MB)

### Production Readiness (Not Changed)
- `CHANNEL_LAYERS` uses `InMemoryChannelLayer` (replace with Redis in production).
- `DEBUG` defaults to `True` and `SECRET_KEY` falls back to `'dev-secret-key'`.
- `MEDIA_URL` is only served by Django when `DEBUG=True`.

---

## UI Fixes (2026-12-06)
- **Profile header** (`profile_page.html`): Replaced absolute avatar positioning and square `.gradient-border` wrapper with a flex/stack layout (`-mt-12 md:-mt-16`) and circular `ring-4` directly on the `<img>` so the avatar never overlaps the display name.
- **Markdown toolbar** (`pages/post_form.html`): Removed `sticky top-20 z-10` from the editor toolbar so it stays in normal flow above the textarea.
- **Save draft button** (`pages/post_form.html`): Removed the misleading "Save draft" button; local autosave status remains.
- **Image size limit** (`validators.py`, `forms.py`, `blog_extras.py`, `pages/post_form.html`): Consolidated on `MAX_IMAGE_MB = 5` in `blogApp/validators.py` and `{% max_image_mb %}` in templates.


- Auth/profile tests: 28 passed. Full suite: 94 passed, 4 skipped. `manage.py check`, `makemigrations --check --dry-run`, `collectstatic --noinput --dry-run`, and `git diff --check` passed.
- Browser: registration and logout worked; settings and profile pages rendered at desktop and 390px mobile widths without horizontal overflow; the profile Activity tab updated through HTMX. The temporary browser account was removed.
- Existing Tailwind CDN warning and a 404 resource warning remain visible in the browser console; no new application runtime error was observed.

## Pages 4: Inbox and Private Messaging migrated (2026-12-02)

### Changes
- Replaced the inbox and private-chat pages with a shared server-rendered messaging page. Conversation search and unread filtering use HTMX; people search returns up to eight active accounts after a two-character query.
- Conversation summaries are built with bounded queries. Threads render the latest 50 messages chronologically, retain the first-unread marker while paging older messages, and mark incoming messages read when the thread opens.
- Added `people-search/` and an HTTP send fallback at `messages/<username>/send/`. The fallback supports HTMX responses and preserves the legacy JSON response fields `ok`, `id`, `body`, `sender`, and `created`.
- WebSocket message frames accept `{ "type": "message", "message": "...", "client_id": "..." }` (the legacy `{ "message": "..." }` shape also works); read frames use `{ "type": "read" }`. Message broadcasts include the saved message ID and timestamp, and the sender's matching `client_id` reconciles optimistic UI messages.
- Read broadcasts carry the reader ID and `up_to` message ID. Notifications are sent to the recipient's user group; the active thread can consume its own notification to avoid duplicate rendering and unread increments.
- Connections require authentication, an active other account, and a distinct recipient. Invalid payloads return structured error frames; message bodies are limited to 2,000 characters and sending is rate-limited.
- Added a reconnecting browser client, safe message DOM rendering, older-message paging, unread badge OOB updates, and desktop/mobile conversation navigation.

---

## Migration Complete (2026-12-05)

### Cleanup Summary
- **Removed 23 legacy templates**: `main.html`, `navbar.html`, `home.html`, `home_old.html`, `post.html`, `post_old.html`, `post_form.html`, `post_form_old.html`, `profile.html`, `profile_old.html`, `login_register.html`, `login_register_old.html`, `update_user.html`, `categories.html`, `category.html`, `activity_page.html`, `activity.html`, `feed.html`, `inbox.html`, `private_chat.html`, `delete.html`, `delete_old.html`, `_uikit.html`.
- **Removed 22 legacy static files**: `static/css/style.css`, `static/js/script.js`, `static/js/private_chat.js`, `static/media/icons/*.svg` (16 files), `static/media/images/Wallpaper_*.jpg` (2 files), `static/media/images/logo1.svg`. (`avatar.webp` was kept pending DB check.)
- **Removed temporary tooling & dead code**: `blogApp/management/commands/seed_demo.py`, `ui_kit_view` and `_ui-kit/` URL, `CustomUserCreationForm`, `CustomUserUpdateForm`, and GET fallbacks on `upvote-post`, `downvote-post`, `toggle-bookmark`, `delete-post`, `delete-message`, and `logout`.

### Rollback
- Git tag: `pre-cleanup` (at commit `45a972c`)
- Backup archive: `C:\Users\Administrator\Documents\Projects\Blog2_backup_precleanup_20261205_0941.zip` (2.84 MB)

### Production Readiness (Not Changed)
- `CHANNEL_LAYERS` uses `InMemoryChannelLayer` (replace with Redis in production).
- `DEBUG` defaults to `True` and `SECRET_KEY` falls back to `'dev-secret-key'`.
- `MEDIA_URL` is only served by Django when `DEBUG=True`.

---

## UI Fixes (2026-12-06)
- **Profile header** (`profile_page.html`): Replaced absolute avatar positioning and square `.gradient-border` wrapper with a flex/stack layout (`-mt-12 md:-mt-16`) and circular `ring-4` directly on the `<img>` so the avatar never overlaps the display name.
- **Markdown toolbar** (`pages/post_form.html`): Removed `sticky top-20 z-10` from the editor toolbar so it stays in normal flow above the textarea.
- **Save draft button** (`pages/post_form.html`): Removed the misleading "Save draft" button; local autosave status remains.
- **Image size limit** (`validators.py`, `forms.py`, `blog_extras.py`, `pages/post_form.html`): Consolidated on `MAX_IMAGE_MB = 5` in `blogApp/validators.py` and `{% max_image_mb %}` in templates.


- Messaging page, query, and consumer tests were added. The full suite passed: 109 tests, 4 skipped; Django checks and JavaScript syntax checks passed.
- Browser verification covered unread filtering, people search, one-time WebSocket send and persistence after reload, and mobile list/thread navigation. No application page errors were observed; the existing Tailwind CDN production warning remains.
- Recorded `messages-real-chat.webm` in the session artifacts folder. It demonstrates opening a conversation, sending a persisted message, and switching between the list and thread at mobile width.

### Remaining migration work
- The legacy inbox/private-chat templates and old private-chat script remain until the final cleanup phase.
- The temporary browser database and server are isolated from the tracked development database and should be removed after browser verification.
- Existing project cleanup items remain: the temporary `seed_demo` command, old frontend assets/templates, and the tracked `staticfiles/` output. Do not remove them before the cleanup phase.
