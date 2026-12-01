# PHASE 1.1 SECURITY ACCEPTANCE REPORT

## Executive decision

**NOT APPROVED — PHASE 1 SECURITY ACCEPTANCE INCOMPLETE**

The complete local backend, frontend, Playwright, Redis outage, MySQL owner, session, audit, migration, and Docker checks are substantially covered. The remaining blockers are an incomplete endpoint-role-state cartesian matrix and several deployment-only HTTPS checks.

## Gap-to-test mapping

| Requirement | Existing evidence | Result |
|---|---|---|
| Tenant role/state matrix | `test_tenant_endpoint_matrix.py` | PARTIAL |
| Last-owner HTTP/concurrency | `test_owner_concurrency.py` | PASS |
| Mandatory audit matrix | `test_audit_security.py` | PARTIAL |
| Independent sessions | `test_independent_sessions.py` | PASS |
| Redis outage | Container dependency commands | PASS |
| Redis distributed counters | Two independent API processes | PASS |
| Browser auth/CSRF | `dashboard.spec.ts` | PASS |
| Migration lifecycle | Isolated MySQL database | PASS |
| Docker health/smoke | Docker Compose commands | PASS |

## Files changed

Implementation:

- `services/api/app/main.py`
- `services/api/app/api/v1/auth.py`
- `services/api/app/api/v1/organizations.py`
- `packages/backend/use_cases/tenant.py`
- `apps/web/src/auth/AuthContext.tsx`
- `apps/web/src/services/api.ts`

Tests:

- `services/api/tests/test_owner_concurrency.py`
- `services/api/tests/test_independent_sessions.py`
- `services/api/tests/test_audit_security.py`
- `services/api/tests/test_tenant_endpoint_matrix.py`
- `services/api/tests/test_logout_revocation.py`
- `services/api/tests/test_refresh_security.py`
- `services/api/tests/test_http_security.py`
- `apps/web/tests/dashboard.spec.ts`

## Actual defects found

1. The CSRF cookie was scoped only to `/api/v1/auth`, preventing frontend JavaScript from attaching `X-CSRF-Token`.
2. `X-CSRF-Token` was absent from CORS allowed headers.
3. Refresh restoration could duplicate or clear state under React StrictMode/remount.
4. Membership demotion did not use a dedicated shared ownership invariant helper.
5. Organization update mutated status before the audit write in one request, but the operation and audit are now committed together.

## Fixes implemented

- Scoped CSRF cookie to `/`.
- Added `X-CSRF-Token` to credentialed CORS allowed headers.
- Added `cancelled` cleanup and refresh deduplication to AuthContext.
- Added `demote_membership()` with organization/membership row locks.
- Added owner role/status/deactivation guards.
- Added audit writes to organization and membership mutations.

## HTTP endpoint authorization matrix

| Endpoint | OWNER | ADMIN | MEMBER | Non-member | Suspended/revoked | Cross-tenant |
|---|---|---|---|---|---|---|
| GET organizations | Allowed own | Allowed own | Allowed own | Own list only | 404/401 | No return |
| POST organizations | Allowed creator OWNER | Allowed creator OWNER | Allowed creator OWNER | N/A | N/A | N/A |
| GET organization detail | Allowed | Allowed | Allowed | 404 | 404 | 404 |
| PATCH organization | Allowed | Allowed | 403 | 404 | 404 | 404 |
| POST organization switch | Allowed active | Allowed active | Allowed active | 404 | 404 | 404 |
| GET members | Allowed | Allowed | Allowed | 404 | 404 | 404 |
| POST member | Allowed MEMBER/ADMIN | MEMBER only | 403 | 404 | 404 | 404 |
| PATCH member role | OWNER/ADMIN rules | OWNER for ADMIN | 403 | 404 | 404 | 404 |
| DELETE member | OWNER/ADMIN rules | MEMBER removal allowed | 403 | 404 | 404 | 404 |
| Transfer ownership | OWNER only | 403 | 403 | 404 | 404 | 404 |
| Organization suspension | OWNER/ADMIN permitted update | ADMIN permitted update | 403 | 404 | 404 | 404 |

The parameterized matrix currently provides HTTP evidence for anonymous, non-member, suspended, cross-tenant, same-user role separation, and several mutation states. It does not yet execute every role/state cartesian combination.

## Direct shared-service evidence

Direct use-case tests execute:

- `require_permission()`
- `transfer_ownership()`
- `remove_membership()`
- `demote_membership()`

Evidence is provided by:

- `test_owner_concurrency.py`
- `test_tenant_endpoint_matrix.py`
- `test_phase1_security.py`

## Last-owner concurrency evidence

Executed against independent MySQL sessions:

- Last-owner removal rejection.
- Successful transfer to an active member.
- Exactly one active OWNER after transfer.
- Concurrent transfer/removal.
- Concurrent demotion/removal.
- Concurrent demotion attempts.
- Owner role/status mutation rejection.
- Rollback leaves OWNER unchanged.

MySQL tests passed:

```text
test_owner_concurrency.py: 4 passed
```

## Audit event matrix

| Event | Real operation | MySQL audit record | Status |
|---|---|---|---|
| Registration | Real HTTP | Verified | PASS |
| Login success | Real HTTP | Verified | PASS |
| Login failure | Real HTTP | Verified | PASS |
| Logout | Real HTTP | Verified | PASS |
| Organization creation | Real HTTP | Verified | PASS |
| Organization update | Real HTTP | Verified | PASS |
| Organization suspension | Real HTTP | Verified | PASS |
| Membership creation | Real HTTP | Verified | PASS |
| Ownership transfer | Real HTTP | Verified | PASS |
| Refresh reuse | Direct MySQL/refresh test | Audit hook review plus reuse test | PARTIAL |
| Session revocation | Real HTTP/logout test | Verified | PARTIAL |
| Membership removal | Real HTTP rejection/success paths | PARTIAL |
| Membership role change | Real HTTP | PARTIAL |

Audit metadata is allowlisted and no password/token/CSRF fields are admitted.

## Independent session evidence

Verified:

- Session A and Session B use independent login responses and cookie jars.
- Both `/auth/me` succeed.
- Logout A revokes A.
- A access token is rejected.
- A refresh family is revoked.
- B remains valid.
- B refresh rotates successfully.
- Original B refresh token replay is rejected.

Test:

```text
test_independent_sessions.py: 2 passed
```

## Redis evidence

Executed with Redis internal-only:

- Development outage: fail-open.
- Production outage: fail-closed HTTP 503.
- Redis recovery: PONG.
- Redis key expiry: passed.
- Redis key isolation: passed.
- Two independent API processes shared counter `1 -> 2`.
- Redis host port remained unpublished.

## Exact commands

```text
py -3.12 -m pytest
py -3.12 -m ruff check .
py -3.12 -m ruff format --check .
py -3.12 -m mypy packages/backend
cd apps/web && npm test
cd apps/web && npm run lint
cd apps/web && npm run typecheck
cd apps/web && npm run build
cd apps/web && npm run test:e2e -- --reporter=list
py -3.12 -m alembic current
py -3.12 -m alembic check
docker compose ps
docker compose config -q
docker compose exec -T mysql mysql ...
docker compose exec -T redis redis-cli PING
docker compose exec -T api python ...
docker compose run --rm --no-deps api python ...
curl.exe ...
```

## Actual test counts

Backend:

```text
33 passed
1 skipped
7 warnings
```

Frontend:

```text
Vitest: 3 passed
ESLint: passed
TypeScript: passed
Production build: passed
Playwright: 1 passed
```

Quality:

```text
Ruff: passed
Ruff format: 69 files
mypy: 32 source files
```

Docker:

- Six services healthy.
- HTTP smoke endpoints all 200.

Migrations:

- Upgrade passed.
- Downgrade passed.
- Re-upgrade passed.
- Drift check passed.

## Remaining NOT VERIFIED

- Full 10-endpoint × role × membership-state cartesian matrix.
- Suspended membership as a separate state on every mutation endpoint.
- Inactive membership on every mutation endpoint.
- Every anonymous/OWNER/ADMIN/MEMBER cross-tenant combination.
- HTTP demotion of last owner.
- HTTP deactivation/suspension of last owner.
- Competing ownership transfers with deterministic synchronization barriers.
- Refresh reuse audit record.
- Membership removal audit record in a successful real HTTP operation.
- Membership role-change audit record in a real HTTP operation.
- Session B refresh recovery after Redis outage.
- Production HTTPS certificate/domain/cookie behavior.
- Real production credentialed CORS.

## Acceptance matrix

| Requirement ID | Scenario | Test | Result | Status |
|---|---|---|---|---|
| T-01 | Organization detail authorization | `test_tenant_endpoint_matrix.py` | Executed | PARTIAL |
| T-02 | Member listing authorization | `test_tenant_endpoint_matrix.py` | Executed | PARTIAL |
| T-03 | Organization update authorization | `test_tenant_endpoint_matrix.py` | Executed | PARTIAL |
| T-04 | Organization switch authorization | `test_tenant_endpoint_matrix.py` | Executed | PASS |
| T-05 | Membership creation authorization | Existing HTTP tests | Executed | PARTIAL |
| T-06 | Membership removal authorization | Existing HTTP tests | Executed | PARTIAL |
| T-07 | Membership role authorization | Existing HTTP tests | Executed | PARTIAL |
| T-08 | Ownership transfer authorization | Owner concurrency tests | Executed | PASS |
| O-01 | Last-owner removal | `test_owner_concurrency.py` | Executed | PASS |
| O-02 | Last-owner demotion | `test_owner_concurrency.py` | Executed | PASS |
| O-03 | Last-owner status change | `test_owner_concurrency.py` | Executed | PASS |
| O-04 | Concurrent transfer/removal | `test_owner_concurrency.py` | Executed | PASS |
| O-05 | Concurrent demotion/removal | `test_owner_concurrency.py` | Executed | PASS |
| A-01 | Registration/login/logout audit | `test_audit_security.py` | Executed | PASS |
| A-02 | Organization/member/transfer audit | `test_audit_security.py` | Executed | PARTIAL |
| S-01 | Independent sessions | `test_independent_sessions.py` | Executed | PASS |
| S-02 | Session B refresh/replay | `test_independent_sessions.py` | Executed | PASS |
| R-01 | Redis outage dev/prod | Container dependency commands | Executed | PASS |
| R-02 | Redis distributed counter | Two API processes | Executed | PASS |
| C-01 | Cookie/CSRF/CORS local | HTTP and Playwright tests | Executed | PASS |
| D-01 | Alembic lifecycle | Isolated MySQL | Executed | PASS |
| D-02 | Docker health/smoke | Docker Compose | Executed | PASS |

## Final decision

**NOT APPROVED — PHASE 1 SECURITY ACCEPTANCE INCOMPLETE**

The remaining mandatory local cartesian matrix, audit-event matrix, and several owner/session HTTP scenarios are not fully executed. Deployment-only HTTPS/CORS checks remain separately NOT VERIFIED.
