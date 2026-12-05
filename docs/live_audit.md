# Live Site & Database Exposure Audit

Generated: 2026-12-05
Branch: `deploy-fix`

## 1. Database Exposure in Git
- `db.sqlite3` **is tracked in git** (`git ls-files db.sqlite3` returns `db.sqlite3`), even though `.gitignore` lists it.
- Recent commits touching `db.sqlite3`: `3ad8425`, `06bb417`, `ed592fb`, `3df923a`, `e1f79fe`.
- Commit `5a66cfce` (deployed on Render `Dev-Den` `main`) is not present in the local repository, so its blob could not be inspected locally.
- **Implication**: Any user accounts, password hashes, posts, comments, or private messages committed to `db.sqlite3` in git history are exposed to anyone with repository access.

## 2. Secret Key & Credentials Audit
- `blogProject/settings.py:21`: `SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'dev-secret-key' if DEBUG else '')`.
- `git log -S "SECRET_KEY ="` shows `5ca4e53` and `68678f0` (no production secret literal in current `settings.py`).

## 3. Recommendations (No Action Taken)
1. Stop tracking `db.sqlite3` with `git rm --cached db.sqlite3` (already in `.gitignore`).
2. If sensitive data was committed, rewrite git history (`git filter-repo --path db.sqlite3 --invert-paths`) and force-push.
3. Rotate `DJANGO_SECRET_KEY` on Render if any production key was ever committed.
4. Move production database to managed Postgres (`DATABASE_URL`).
