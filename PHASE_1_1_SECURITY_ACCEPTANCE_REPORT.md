# PHASE 1.1 SECURITY ACCEPTANCE REPORT

## Executive decision

**APPROVED — PHASE 1.1 SECURITY ACCEPTANCE COMPLETE**

The final local acceptance is complete. The earlier sections below preserve the prior closure report and are historical baseline only; their test claims are superseded by the requirement mapping and actual results in the final closure update and [PHASE_1_1_ACCEPTANCE_MATRIX.md](PHASE_1_1_ACCEPTANCE_MATRIX.md). Production HTTPS/domain and live production CORS remain deployment-only evidence and are not verified here.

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

## Continuation audit - 2026-12-01

The sections above are the prior report and are retained as historical baseline. Their PASS labels were not treated as current test evidence. The repository now has an explicit requirement-to-test mapping below, based on current source inspection and the test execution recorded in this continuation.

### Requirement-to-existing-test mapping

| Requirement | Existing/current test evidence | Verified in this continuation | Assessment |
|---|---|---|---|
| T-01 Organization detail authorization | `test_tenant_endpoint_matrix.py::test_complete_tenant_endpoint_matrix`; `test_phase1_security.py` cross-tenant checks | Anonymous, non-member, suspended organization, and cross-tenant denial paths executed | PARTIAL: full role and membership-state combinations are not enumerated |
| T-02 Member listing authorization | `test_tenant_role_matrix.py::test_member_listing_role_matrix`; endpoint matrix | OWNER, ADMIN, and MEMBER active listing paths executed; non-member/cross-tenant denial exercised | PARTIAL: suspended/revoked membership combinations are missing |
| T-03 Organization update authorization | `test_tenant_role_matrix.py::test_update_endpoint_role_membership_state_matrix`; endpoint matrix | OWNER/ADMIN allowed, MEMBER denied, revoked OWNER denied | PARTIAL: suspended membership and every endpoint/state combination are not covered |
| T-04 Organization switch authorization | `test_tenant_endpoint_matrix.py`; `test_phase1_security.py` | Own-tenant success and cross-tenant denial executed | PARTIAL: the complete role/state matrix is missing |
| T-05 Membership creation authorization | `test_tenant_role_matrix.py::test_member_creation_role_matrix`; audit HTTP test | ADMIN and MEMBER outcomes executed; successful OWNER creation exercised by real HTTP audit test | PARTIAL: suspended/revoked and cross-tenant combinations are incomplete |
| T-06 Membership role change authorization | `test_audit_security.py::test_membership_and_ownership_audit_events_exist`; endpoint matrix | Successful OWNER role change and its scoped audit record verified | PARTIAL: actor role/state and target state matrix remains incomplete |
| T-07 Membership removal authorization | `test_audit_security.py::test_membership_and_ownership_audit_events_exist`; owner concurrency tests | Successful real HTTP removal and audit record verified; direct owner invariants executed | PARTIAL: complete role/state and cross-tenant matrix remains incomplete |
| T-08 Ownership transfer authorization | Audit HTTP test; `test_owner_concurrency.py`; `test_phase1_security.py` | Successful HTTP transfer and direct ownership invariants executed | PARTIAL: endpoint-role-state combinations are not complete |
| O-01 Last-owner removal | `test_owner_concurrency.py` | Direct-use-case checks and HTTP last-owner guard suite executed | PASS for tested paths |
| O-02 Last-owner demotion | `test_owner_concurrency.py::test_http_rejects_demotion_and_suspension_of_last_owner` | Real HTTP demotion rejection and unchanged OWNER state verified | PASS for tested paths |
| O-03 Last-owner status change | Same HTTP regression plus direct role/status invariant test | Real HTTP suspension rejection and unchanged active OWNER state verified | PASS for tested paths |
| O-04/O-05 Concurrent ownership changes | `test_owner_concurrency.py` | Threaded transfer/removal and demotion/removal scenarios executed | PARTIAL: tests do not use deterministic synchronization barriers |
| A-01 Registration, login, logout audit | `test_audit_security.py::test_mandatory_audit_events_exist_after_real_http_operations` | Real HTTP registration, failed/successful login, logout, organization create/update/suspend executed and event presence asserted | PASS for these actions; explicit session DELETE audit is not covered |
| A-02 Membership and ownership audit | `test_audit_security.py::test_membership_and_ownership_audit_events_exist` | Successful membership create, role change, removal, and ownership transfer records asserted by organization ID | PASS for these actions |
| A-03 Refresh reuse audit | `test_audit_security.py::test_refresh_reuse_audit_event_exists_after_real_http_replay` | Real HTTP rotation and replay verified; reuse audit metadata asserted | PASS for this path |
| S-01/S-02 Independent sessions and refresh replay | `test_independent_sessions.py` | Both independent-session tests executed | PASS for tested paths |
| R-01 Redis outage behavior | Prior report describes container checks; no matching executed test in this continuation | Not rerun | NOT REVERIFIED |
| R-02 Distributed Redis counters / expiry / isolation | `test_http_security.py::test_auth_rate_limit_keys_are_isolated_and_expire` is explicitly skipped from host context | Skipped in the focused suite | NOT VERIFIED |
| C-01 Local cookie, CSRF, Origin, and CORS | `test_http_security.py`, `test_logout_revocation.py`, `test_audit_security.py` | HTTP CSRF/Origin rejection and logout cookie/session behavior executed | PASS for covered local HTTP paths; browser E2E was not rerun |
| D-01 Migration lifecycle | Alembic | Upgrade to head executed on the isolated schema | PARTIAL: downgrade, re-upgrade, and drift checks were not run |
| D-02 Docker health/smoke | `docker compose ps` | All six configured services reported healthy | PARTIAL: HTTP smoke endpoints were not rerun |
| HTTPS certificates/domain and production credentialed CORS | Deployment environment checks from prior report | No production HTTPS endpoint/domain is configured in this local environment | NOT VERIFIED; deployment evidence remains outstanding |

### Actual execution in this continuation

The focused security suite ran against the isolated `phase11_acceptance` schema, after applying Alembic migrations. A temporary TCP bridge let the API container's Python 3.12 test process reach MySQL using the host address hardcoded in the existing test helpers. The suite's per-minute limit was raised to avoid the shared development Redis counter throttling unrelated tests; therefore this run does not verify rate-limit thresholds.

```text
docker compose ps
Result: exit 0; api, mcp, mysql, redis, web, and worker reported healthy.

docker compose exec -T -e DATABASE_NAME=phase11_acceptance api python -m alembic upgrade head
Result: exit 0; both existing migrations applied to phase11_acceptance.

docker compose exec -T -e DATABASE_NAME=phase11_acceptance -e AUTH_RATE_LIMIT_PER_MINUTE=10000 api python -
Input: temporary MySQL TCP bridge and pytest.main() for:
  services/api/tests/test_tenant_endpoint_matrix.py
  services/api/tests/test_tenant_role_matrix.py
  services/api/tests/test_audit_security.py
  services/api/tests/test_owner_concurrency.py
  services/api/tests/test_independent_sessions.py
  services/api/tests/test_refresh_security.py
  services/api/tests/test_logout_revocation.py
  services/api/tests/test_http_security.py
  services/api/tests/test_phase1_security.py
Result: 33 passed, 1 skipped, 10 warnings, exit 0.

docker compose exec -T api python -m ruff check --no-cache /app/services/api/tests/test_audit_security.py /app/services/api/tests/test_owner_concurrency.py
Result: All checks passed.

docker compose exec -T api python -m ruff format --check --no-cache /app/services/api/tests/test_audit_security.py /app/services/api/tests/test_owner_concurrency.py
Result: 2 files already formatted.

git diff --check
Result: exit 0; no whitespace errors.

docker compose exec -T -e DATABASE_NAME=phase11_acceptance api python -
Input: temporary MySQL TCP bridge and deletion of test rows from AuditLog,
RefreshToken, AuthSession, OrganizationMembership, Organization, and User.
Result: test rows cleared; migrated schema retained.
```

The explicit `py -3.12 -m pytest ...` attempt failed because Python 3.12 is not installed on the host. `python -m pytest ...` under the available Python 3.14 failed collection because SQLAlchemy and pydantic-settings were absent. Installing the project extras into Python 3.14 also failed: pinned `pydantic-core==2.33.2` cannot build with that runtime because its PyO3 version supports at most Python 3.13. The current test execution therefore used the repository's Python 3.12 API container.

The first container suite attempt, before overriding the shared rate limit, reported 12 failures and 19 passes: the API returned 429 after the development Redis counter reached its configured threshold across unrelated tests. The first corrected run then reported 1 audit-test failure caused by comparing a string ID to the SQLAlchemy UUID column; the assertion was corrected and the final combined run passed.

### Changes made during continuation

- `services/api/tests/test_audit_security.py`: require a successful role-change result, exercise a successful membership removal, scope membership audit checks to the created organization, and verify the refresh-reuse audit record after real HTTP replay.
- `services/api/tests/test_owner_concurrency.py`: add real HTTP checks that reject demotion and suspension of the sole active owner and confirm the owner remains active.

### Current acceptance decision

**NOT APPROVED - PHASE 1 SECURITY ACCEPTANCE IS STILL INCOMPLETE.** The updated acceptance tests pass for the scenarios executed, but the complete endpoint x role x membership-state matrix is still missing. Redis outage/distributed-counter behavior, session DELETE audit, browser E2E, full migration lifecycle, smoke endpoints, and deployment HTTPS/CORS evidence also remain unverified in this continuation. No Phase 2 work was started.

## Final closure update - 2026-12-01

The historical report above is retained as the baseline. Its earlier status statements are superseded by the current tests, command outputs, and final decision in [PHASE_1_1_ACCEPTANCE_MATRIX.md](PHASE_1_1_ACCEPTANCE_MATRIX.md).

### Work completed and verified

- Added the complete HTTP tenant authorization acceptance matrix for nine tenant operations across OWNER, ADMIN, MEMBER, active, suspended, revoked, inactive, and invited membership states. It also covers anonymous requests, non-members, cross-tenant identifiers, same-user role differences across tenants, organization collection visibility/creation, member target states, and organization suspension.
- Added MySQL migration `20261201_0003` to support suspended/inactive membership states. Its downgrade refuses to remove support while records in either state exist.
- Added deterministic synchronization barriers to competing ownership transfer/demotion/removal tests and verified that one active OWNER remains.
- Removed a pre-existing unused import found by the repository-wide Ruff scan; final Ruff lint and format checks pass for the full Python source tree.
- Verified real persisted audit rows for authentication, organization, membership, ownership, refresh-reuse, and session-revocation operations.
- Corrected logout cookie clearing so the CSRF cookie is expired at `/`; refresh deletion retains `/api/v1/auth`. Both deletion attributes are asserted.
- Replaced the host-context Redis skip with live Redis checks for route isolation, counter expiry, development fail-open, production fail-closed, and counters shared by two independent Uvicorn processes.
- Verified Session B can refresh after Session A logout while the development rate-limit backend has a connection failure; rotation and replay revocation still hold.
- Extended Playwright coverage through organization switch, member add/remove, unauthorized mutation rejection, reload restoration, and logout.
- Verified migration downgrade/re-upgrade/drift on the isolated `phase11_acceptance` database. Acceptance-generated rows were cleared before downgrade; the schema was retained at head.

### Files changed in final closure

- Reports: `PHASE_1_1_SECURITY_ACCEPTANCE_REPORT.md`, `PHASE_1_1_ACCEPTANCE_MATRIX.md`.
- Schema/domain: `migrations/versions/20261201_0003_membership_inactive_states.py`, `packages/backend/database/models/membership.py`, `packages/backend/security/exceptions.py`, `packages/backend/use_cases/refresh.py`, `packages/backend/use_cases/tenant.py`.
- API: `services/api/app/api/v1/auth.py`.
- Security tests: `services/api/tests/test_audit_security.py`, `test_http_security.py`, `test_independent_sessions.py`, `test_logout_revocation.py`, `test_owner_concurrency.py`, `test_refresh_security.py`, `test_tenant_authorization_acceptance_matrix.py`, `test_tenant_role_matrix.py`.
- Browser tests: `apps/web/playwright.config.ts`, `apps/web/tests/dashboard.spec.ts`.

### Actual final results

```text
Full backend suite: 329 passed, 12 warnings, 189.18s, exit 0
Independent-session follow-up after Redis-outage assertion: 2 passed
Frontend Vitest: 3 passed
Frontend ESLint: passed
Frontend TypeScript typecheck: passed
Frontend production build: passed
Playwright E2E: 1 passed, exit 0
Repository-wide Ruff lint: passed
Repository-wide Ruff format: 76 files already formatted
mypy packages/backend: no issues in 32 source files
Alembic downgrade, upgrade, and drift check: passed
Docker Compose health: all six services healthy
Redis PING: PONG; Redis published host ports: 0
Local smoke: seven API, MCP, docs, readiness, dependency, and web endpoints returned HTTP 200
git diff --check: passed
```

The full backend suite and browser E2E ran against the isolated `phase11_acceptance` schema. After adding the Redis-outage assertion to the independent-session test, that entire module was rerun and passed. No test used the normal `whatsapp_hub` database. Python 3.12 was supplied by the API container because that runtime was unavailable on the host. Warnings were pytest configuration/cache-permission and Starlette/httpx deprecations; they did not fail tests.

### Remaining deployment evidence

No production domain, certificate, or deployed CORS configuration was available. The Secure cookie attribute and trusted-origin policy were verified locally, but a live HTTPS handshake and production credentialed CORS remain **NOT VERIFIED**. This deployment-only limitation is recorded separately in the acceptance matrix and does not block local Phase 1.1 closure.

### Final decision

**APPROVED — PHASE 1.1 SECURITY ACCEPTANCE COMPLETE**

No Phase 2 work was started.
