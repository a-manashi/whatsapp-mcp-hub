# Testing Strategy

- Backend unit tests validate configuration, health, metadata imports, and task behavior.
- Integration tests use isolated infrastructure and do not modify personal databases.
- Database tests cover migrations with a disposable database.
- Frontend tests use Vitest and Testing Library.
- Browser tests use Playwright for dashboard loading.
- Browser verification covers the dashboard, visible sidebar, navigation, and not-found route.
- Security tests verify secret-safe responses and configuration failures.

## Phase 1 security verification

- MySQL refresh integration tests verify one-success concurrent rotation, consumed-token reuse and family revocation.
- MySQL ownership tests verify direct transfer, cross-organization rejection and sole-owner protection.
- API security tests verify cross-tenant organization/membership denial, revoked membership, suspended organizations and CSRF/cookie mismatch rejection.
- Redis-backed rate-limit key isolation is tested inside the Compose network.
- Audit metadata tests verify that secret and cookie fields are excluded.

Commands:
- pytest
- cd apps/web && npm test
- cd apps/web && npm run build
- cd apps/web && npm run test:e2e
- py -3.12 -m ruff check services packages migrations
- py -3.12 -m mypy packages/backend
- docker compose exec redis redis-cli ping
- docker compose config
- python infrastructure/scripts/smoke_test.py
