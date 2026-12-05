# DevBlog — Django + HTMX + Alpine.js + Channels

A full-stack blog platform with user authentication, Markdown posts, voting & bookmarks, real-time private messaging over WebSockets, and an HTMX/Alpine.js frontend.

## Tech Stack
- **Backend**: Django 6.0, Python 3.14, Daphne / Django Channels 4.3, SQLite, WhiteNoise, `django-htmx`, `nh3` + `Markdown`
- **Frontend**: Tailwind CSS (CDN), Alpine.js 3, HTMX 2, Lucide Icons

## Setup (Windows / PowerShell)
1. Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Run migrations and create a superuser:
   ```powershell
   .\venv\Scripts\python.exe manage.py migrate
   .\venv\Scripts\python.exe manage.py createsuperuser
   ```
4. Start the development server:
   ```powershell
   .\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
   ```
5. Run tests:
   ```powershell
   .\venv\Scripts\python.exe manage.py test
   ```

## Project Structure
- `blogProject/`: `settings.py`, `urls.py`, `asgi.py`, `wsgi.py`
- `blogApp/`: models, views, forms, `queries.py`, `activity.py`, `markup.py`, `htmx_utils.py`, `templatetags/blog_extras.py`
  - `templates/blogApp/base.html`: shared shell
  - `templates/blogApp/pages/`: page templates (`home.html`, `categories.html`, `activity.html`, `post_detail.html`, `post_form.html`, `messages.html`) plus `auth.html`, `profile_page.html`, `update_user_page.html`
  - `templates/blogApp/partials/`: reusable HTMX/Alpine partials
- `chat/`: `consumers.py` (`PrivateChatConsumer`, `NotificationConsumer`), `routing.py`, `models.py`
- `static/`: `css/app.css`, `js/app.js`, `js/chat.js`, `media/images/avatar.svg`, `media/images/favicon.ico`

## Frontend Conventions
- All pages extend `blogApp/base.html`; page scripts go in `{% block extra_scripts %}` using Alpine `x-data`.
- HTMX partial responses use `render_htmx()` from `blogApp/htmx_utils.py`.
- Auth forms (`login`, `register`, `logout`) use `hx-boost="false"`; `logout` is POST-only with `{% csrf_token %}`.
- Tailwind utility classes are written out in full (e.g. via `category_classes` filter).

## Deploying
See [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md) for Render build/start commands, health check, and environment variables.
