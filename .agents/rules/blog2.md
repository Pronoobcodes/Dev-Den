# Blog2 project rules

## Environment (Windows, PowerShell)
- The "py" launcher uses the SYSTEM Python, not the venv. ALWAYS run Python through the venv: .\venv\Scripts\python.exe (manage.py, pip, tests, everything).
- Use PowerShell-compatible commands only. Keep command output short.
- Stack: Django 6.0, Python 3.14, Daphne/Channels (chat app), SQLite, WhiteNoise, django-htmx, custom user model blogApp.User (email is USERNAME_FIELD).

## Git
- Work only on branch frontend-redesign. Commit after each phase with the message given in the prompt.
- Never commit: venv/, db.sqlite3, .env, media uploads, backup zips.

## Migration project (completed)
- Migration from the old frontend to the v0 frontend is complete; old templates and old static assets have been removed.
- New pages extend blogApp/base.html. Page scripts go inside {% block extra_scripts %} (rendered inside the body) and use Alpine x-data only (no unmanaged global listeners).
- Views return partials through render_htmx() from blogApp/htmx_utils.py.
- Login, register and logout use hx-boost="false". Logout is a POST form with {% csrf_token %}.
- Tailwind classes must be written out in full (no string concatenation); use the category_classes filter.
- Never output unsanitized user HTML.

## Working style
- Do one step at a time. When a step is finished, give a short summary (under 25 lines) including failures and decisions you made yourself, then STOP and wait.