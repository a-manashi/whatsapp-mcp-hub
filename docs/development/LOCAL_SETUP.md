# Local Setup

## Prerequisites
- Docker Desktop with Docker Compose
- Python 3.12+
- Node.js 24+

## Setup
1. Copy `.env.example` to `.env` and replace development placeholders. Keep `DATABASE_HOST=127.0.0.1` for host-run migrations; Compose overrides the API's database host with the internal DNS name `mysql`.
2. Install Python dependencies: `py -3.12 -m pip install -r requirements.lock`, then `py -3.12 -m pip install --no-deps -e .`.
3. Install frontend dependencies: `cd apps/web && npm install`.
4. Start infrastructure: `docker compose up -d --build`.
5. Apply migrations: `py -3.12 -m alembic upgrade head`.

## URLs
- Web: http://localhost:5173
- API: http://localhost:8002
- Swagger: http://localhost:8002/docs
- MCP: http://localhost:8001/health
- MySQL: localhost:3306 (loopback only)
- Redis: internal to the Compose network; check with `docker compose exec redis redis-cli ping`

`API_PORT` selects the host API port (default 8002); the API container continues to listen on 8000. This avoids clashing with the unrelated HomeAssist backend publishing host port 8000. `DATABASE_PORT` selects the loopback-only MySQL host port. Redis has no host port mapping. Container-to-container services use `mysql` and `redis` DNS names.

Compose reads `.env` for interpolation; `.env.example` is a template to copy. If setting `REDIS_PASSWORD`, also update both `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` with that password. Never use development placeholders in production.

To refresh the Python lockfile, install the pinned lock-generation tool with `py -3.12 -m pip install pip-tools==7.4.1`, then run `py -3.12 -m piptools compile --generate-hashes --allow-unsafe --strip-extras --extra dev --output-file requirements.lock pyproject.toml`. The lock pins direct, transitive, and build-system dependencies with hashes. Install reproducibly with `py -3.12 -m pip install -r requirements.lock`, followed by `py -3.12 -m pip install --no-deps -e .`.

## Phase 1 authentication

The API exposes registration, login, refresh, logout, current-user, session-management, organization, membership and ownership endpoints under `/api/v1`.

Access tokens are kept in memory by the frontend. Refresh credentials use HttpOnly cookies, an allowed refresh cookie path, configurable Secure/SameSite attributes, and double-submit CSRF validation for refresh/logout. Configure `JWT_ISSUER`, `JWT_AUDIENCE`, `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS`, `REFRESH_COOKIE_SECURE`, `REFRESH_COOKIE_SAMESITE`, `CSRF_TRUSTED_ORIGINS`, `AUTH_RATE_LIMIT_PER_MINUTE`, and `AUTH_RATE_LIMIT_BACKEND`.

Email verification and email-delivered password reset remain deferred. The API does not falsely mark registered users verified and no password-reset delivery is claimed.
