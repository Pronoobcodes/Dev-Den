# Cleanup Reference Inventory & Report

Generated: 2026-12-05
Branch: `frontend-redesign`

## 1. Templates on Disk

### Old / Legacy Templates (DELETE candidates)
| Path | What it is | Referenced by | Verdict |
|---|---|---|---|
| `blogApp/templates/blogApp/main.html` | Old base layout | Only old templates (`activity_page.html`, `categories.html`, `delete.html`, `delete_old.html`, `home.html`, `home_old.html`, `inbox.html`, `login_register.html`, `login_register_old.html`, `post.html`, `post_form.html`, `post_form_old.html`, `post_old.html`, `private_chat.html`, `profile.html`, `profile_old.html`, `update_user.html`) | DELETE |
| `blogApp/templates/blogApp/navbar.html` | Old navbar | Only old `main.html` | DELETE |
| `blogApp/templates/blogApp/home.html` | Old home page | Unreferenced | DELETE |
| `blogApp/templates/blogApp/home_old.html` | Old home backup | Unreferenced | DELETE |
| `blogApp/templates/blogApp/post.html` | Old post detail | Unreferenced | DELETE |
| `blogApp/templates/blogApp/post_old.html` | Old post backup | Unreferenced | DELETE |
| `blogApp/templates/blogApp/post_form.html` | Old post form | Unreferenced | DELETE |
| `blogApp/templates/blogApp/post_form_old.html` | Old post form backup | Unreferenced | DELETE |
| `blogApp/templates/blogApp/profile.html` | Old profile page | Unreferenced | DELETE |
| `blogApp/templates/blogApp/profile_old.html` | Old profile backup | Unreferenced | DELETE |
| `blogApp/templates/blogApp/login_register.html` | Old auth page | Unreferenced | DELETE |
| `blogApp/templates/blogApp/login_register_old.html` | Old auth backup | Unreferenced | DELETE |
| `blogApp/templates/blogApp/update_user.html` | Old update user | Unreferenced | DELETE |
| `blogApp/templates/blogApp/categories.html` | Old categories | Unreferenced | DELETE |
| `blogApp/templates/blogApp/category.html` | Old category partial | Only old `home.html`, `home_old.html`, `profile.html`, `profile_old.html` | DELETE |
| `blogApp/templates/blogApp/activity_page.html` | Old activity page | Unreferenced | DELETE |
| `blogApp/templates/blogApp/activity.html` | Old activity partial | Only old templates | DELETE |
| `blogApp/templates/blogApp/feed.html` | Old feed partial | Only old `home.html`, `home_old.html`, `profile.html`, `profile_old.html`, and dead branches in `views.py:232,234` | DELETE |
| `blogApp/templates/blogApp/inbox.html` | Old inbox page | Unreferenced | DELETE |
| `blogApp/templates/blogApp/private_chat.html` | Old private chat | Unreferenced | DELETE |
| `blogApp/templates/blogApp/delete.html` | Old delete confirm | `views.py:563,623` (GET fallback removed in Phase 2.1) | DELETE |
| `blogApp/templates/blogApp/delete_old.html` | Old delete backup | Unreferenced | DELETE |
| `blogApp/templates/blogApp/_uikit.html` | Temporary UI kit | `views.py:1129`, `test_foundation.py:246` (removed in Phase 2.2) | DELETE |

### New Templates (KEEP)
- `blogApp/templates/blogApp/base.html` — KEEP
- `blogApp/templates/blogApp/auth.html`, `profile_page.html`, `update_user_page.html` — KEEP (active migrated pages)
- `blogApp/templates/blogApp/pages/*` (`activity.html`, `categories.html`, `home.html`, `messages.html`, `post_detail.html`, `post_form.html`) — KEEP
- `blogApp/templates/blogApp/partials/*` (all 37 partials) — KEEP

## 2. Static Files

| Path | What it is | Referenced by | Verdict |
|---|---|---|---|
| `static/css/style.css` | Old stylesheet | `main.html:9` (being deleted) | DELETE |
| `static/js/script.js` | Old global script | `main.html:27` (being deleted) | DELETE |
| `static/js/private_chat.js` | Old chat script | `private_chat.html:33` (being deleted) | DELETE |
| `static/media/icons/*.svg` (16 files) | Old SVG icons | Replaced by Lucide CDN | DELETE |
| `static/media/images/Wallpaper_-_042.jpg` | Old wallpaper | Unreferenced | DELETE |
| `static/media/images/Wallpaper_-_095.jpg` | Old wallpaper | Unreferenced | DELETE |
| `static/media/images/logo1.svg` | Old logo | `navbar.html:5` (being deleted) | DELETE |
| `static/media/images/avatar.webp` | Legacy avatar | Unreferenced in code; pending DB check | REVIEW |
| `static/css/app.css` | New stylesheet | `base.html` | KEEP |
| `static/js/app.js` | New global script | `base.html` | KEEP |
| `static/js/chat.js` | New chat script | `pages/messages.html` | KEEP |
| `static/media/images/avatar.svg` | Default User avatar | `User.avatar` default & `avatar_url` | KEEP |
| `static/media/images/favicon.ico` | Site favicon | `base.html` | KEEP |

## 3. Python Code & Temporary Tooling

| Symbol / Path | What it is | Referenced by | Verdict |
|---|---|---|---|
| `CustomUserCreationForm` (`blogApp/forms.py:145`) | Old registration form | Unreferenced outside `forms.py` | DELETE |
| `CustomUserUpdateForm` (`blogApp/forms.py:150`) | Old profile update form | Unreferenced outside `forms.py` | DELETE |
| `ui_kit_view` (`blogApp/views.py:1126`) & `ui-kit` URL (`blogApp/urls.py:33`) | Temporary UI kit | `test_foundation.py:246` | DELETE |
| `blogApp/management/commands/seed_demo.py` | Temporary demo seeder | Untracked | DELETE |
