# Architecture

The repository is an application monorepo: React is in apps/web, independently runnable Python services are in services, and framework-neutral foundations live in packages/backend.

- The REST API owns HTTP concerns and thin routes.
- The MCP service is independent and must not import REST routes.
- The Celery worker executes background tasks and will share application services with the API and MCP service.
- packages/backend contains domain, use cases, provider abstractions, database, security, events, and common boundaries.

Docker Compose provides mysql, redis, api, mcp, worker, and web containers on an internal network. Local host ports are bound to loopback: 5173 (web), 8002 (API), 8001 (MCP), and 3306 (MySQL). Redis is internal-only. The API listens on container port 8000; host port 8000 is reserved by the unrelated HomeAssist Compose project on the inspected development machine. Container-to-container traffic uses Docker DNS names.

Future production deployment will use external managed databases and caches, secret management, TLS, and hardened authorization.

## Phase 1 authentication and tenancy

- Access tokens are short-lived bearer credentials validated against issuer, audience, algorithm, expiry and server-side auth sessions.
- Refresh tokens are random credentials stored only as SHA-256 hashes. A refresh row is consumed once and a new descendant token is created atomically; reuse revokes the family.
- Refresh cookies are HttpOnly. The CSRF cookie is readable by the frontend and the refresh/logout requests require a matching `X-CSRF-Token`. Refresh/logout require the configured trusted Origin.
- Redis provides shared process-authentication rate-limit counters. Development may fail open for rate-limit backend availability; production fails closed with 503.
- Tenant authorization is resolved from the authenticated user and database memberships, never from client tenant IDs or JWT tenant claims.
