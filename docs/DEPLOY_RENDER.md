# Deploying DevBlog on Render

## Render Dashboard Settings
- **Build Command**: `./build.sh`
- **Start Command**: `daphne --proxy-headers -b 0.0.0.0 -p $PORT blogProject.asgi:application`
- **Health Check Path**: `/healthz/`

## Environment Variables
- `PYTHON_VERSION`: `3.13.4` (also pinned in `.python-version`)
- `DJANGO_SECRET_KEY`: **Required** in production. Generate with:
  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(50))"
  ```
- `DJANGO_DEBUG`: Optional (`False` by default when `RENDER` is set)
- `EXTRA_ALLOWED_HOSTS`: Optional comma-separated custom domains
- `EXTRA_CSRF_TRUSTED_ORIGINS`: Optional comma-separated `https://...` origins

## First Deploy & Rollback
1. Set the dashboard Build Command, Start Command, Health Check Path, and environment variables above.
2. Push to the connected branch and trigger a manual deploy if needed.
3. Verify `/healthz/` returns `200 ok`.
4. To roll back, use Render's **Rollback** button on the previous healthy deploy or revert the commit on the branch.

## Known Limits Until Next Step
- **Ephemeral SQLite**: Data resets on every deploy until Postgres (`DATABASE_URL`) is configured.
- **Media uploads**: User-uploaded avatars and post images are not persisted or served when `DEBUG=False`.
- **CDN assets**: Tailwind, Alpine.js, HTMX, and Lucide are loaded from CDNs.
- **Channel layer**: `InMemoryChannelLayer` supports a single process only.
- **No password reset** flow yet.

## Production Readiness (Still Open)
- Postgres via `DATABASE_URL`
- Persistent media storage (S3 / R2 / Render Disk)
- Compiled Tailwind CSS & local vendoring / SRI for JS libraries
- Redis channel layer (`channels_redis`)
- `SECURE_SSL_REDIRECT` and HSTS (`SECURE_HSTS_SECONDS`)
- Error monitoring and automated database backups
