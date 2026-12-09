# Career Counseling Platform — Setup & Deployment Guide

## Local Development Setup
1. Install Python 3.12+ (and MySQL 8.x if using `DB_ENGINE=mysql`, or set `DB_ENGINE=sqlite3` for local dev).
2. Copy `.env.example` to `.env` and fill in your local/service values. Never commit `.env`.
3. Create/activate a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   pip install -r requirements.txt
   ```
4. Apply migrations, seed the sanitized curriculum dataset (`career/fixtures/curriculum_seed.json`), collect static files, and create an admin user:
   ```bash
   python manage.py migrate
   python manage.py seed_data
   python manage.py collectstatic --noinput
   python manage.py createsuperuser
   ```
5. Run tests & system checks:
   ```bash
   python manage.py test
   python manage.py check --deploy
   ```

## Production Deployment Options
* **Docker Compose** (App + MySQL 8.0):
  ```bash
  docker compose up --build -d
  ```
* **Linux WSGI (Gunicorn + WhiteNoise)**:
  ```bash
  gunicorn career_counseling.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60
  ```
* **Windows WSGI (Waitress + WhiteNoise)**:
  ```bash
  waitress-serve --host=0.0.0.0 --port=8000 career_counseling.wsgi:application
  ```
* See `deploy/nginx.conf.example` for reverse-proxy TLS, `/static/`, and `/media/` configuration.

## API Integrations
* `GOOGLE_API_KEY` + `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) for the career chatbot.
* `GOOGLE_OAUTH_CLIENT_ID` + `GOOGLE_OAUTH_CLIENT_SECRET` for Google login (callback: `/accounts/google/login/callback/`).
* `SERPAPI_API_KEY` + `JOBS_CACHE_TTL` (default `1800`s) for cached job listings (`/api/jobs/`).
* `EMAIL_HOST_USER` + `EMAIL_HOST_PASSWORD` for password reset & email verification (defaults to console backend when unset).
* Optional scaling/monitoring: `REDIS_URL` (distributed cache & rate limiting), `USE_S3_MEDIA=True` (with `django-storages` + `boto3`), and `SENTRY_DSN` (with `sentry-sdk`).
