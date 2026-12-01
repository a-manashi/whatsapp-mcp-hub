# Phase 1.1 Security Acceptance Matrix

This matrix is based on current repository tests and execution in this continuation. The earlier closure report is retained as historical context; its previous PASS claims were not used as evidence here.

## Requirement mapping

| Requirement ID | Scenario | Endpoint/component | Test file | Test function | Actual command | Result | Evidence | Status | Exclusion rationale |
|---|---|---|---|---|---|---|---|---|---|
| T-01 | Organization detail requires active membership in the addressed tenant | `GET /api/v1/organizations/{id}` | `services/api/tests/test_tenant_authorization_acceptance_matrix.py` | `test_tenant_endpoint_role_and_membership_state_matrix` | C1 | OWNER/ADMIN/MEMBER across active, suspended, revoked, inactive, invited; anonymous/non-member and foreign tenant also exercised | HTTP result plus before/after database snapshots | PASS | None |
| T-02 | Member listing authorization | `GET /api/v1/organizations/{id}/members` | same | same | C1 | Same role/state and cross-tenant coverage | HTTP result plus database snapshots | PASS | None |
| T-03 | Organization update authorization | `PATCH /api/v1/organizations/{id}` | same | same | C1 | OWNER/ADMIN allowed; MEMBER and non-active memberships denied; state unchanged on denial | HTTP result and persisted organization state | PASS | None |
| T-04 | Organization suspension authorization | `PATCH /api/v1/organizations/{id}` with `status=suspended` | same | same | C1 | OWNER/ADMIN can suspend; MEMBER and non-active memberships denied; suspended organization is unavailable to all roles | HTTP result and persisted organization state | PASS | None |
| T-05 | Switch authorization and session organization context | `POST /api/v1/organizations/{id}/switch` | same | same | C1 | Active members can switch; non-active, anonymous, and foreign tenant access denied | HTTP results and session snapshot | PASS | None |
| T-06 | Membership creation authorization | `POST /api/v1/organizations/{id}/members` | same | same | C1 | Role/state matrix; only authorized active OWNER/ADMIN paths mutate; foreign identifiers denied | HTTP result and member count snapshot | PASS | None |
| T-07 | Membership removal authorization | `DELETE /api/v1/organizations/{id}/members/{membership_id}` | same | same | C1 | Actor role/state matrix and target active/suspended/revoked/inactive/invited states | HTTP result and persisted member count/state | PASS | None |
| T-08 | Membership role update authorization | `PATCH /api/v1/organizations/{id}/members/{membership_id}` | same | same | C1 | Actor role/state and target state cases; member cannot escalate or mutate own membership | HTTP result and persisted role/state | PASS | None |
| T-09 | Ownership transfer authorization | `POST /api/v1/organizations/{id}/transfer-ownership` | same | `test_tenant_endpoint_role_and_membership_state_matrix`; `test_ownership_transfer_requires_an_active_target` | C1 | OWNER-only; target must be active; actor and tenant membership states covered | HTTP result and persisted owner roles | PASS | None |
| T-10 | Tenant collection visibility, creation, and authentication | `GET/POST /api/v1/organizations` | same | `test_organization_collection_visibility_and_creation`; `test_organization_collection_requires_authentication` | C1 | Active membership visibility, non-active exclusion, creation as OWNER, anonymous denial | HTTP result and response role/IDs | PASS | None |
| T-11 | Unsupported organization deactivation is rejected without mutation | Organization update | same | `test_organization_deactivated_status_is_rejected_as_unsupported` | C1 | `deactivated` is not a supported organization status; request returns 400 and persisted state is unchanged | HTTP status and before/after snapshot | PASS (rejection) | No persisted deactivated organization state exists in this phase/API |
| X-01 | Cross-tenant identifiers cannot be used by another tenant's OWNER, ADMIN, or MEMBER | All nine tenant-scoped operations in the matrix | same | `test_tenant_endpoint_cross_organization_identifiers_are_denied` | C1 | 27 role/operation combinations denied; foreign tenant state remains unchanged | HTTP results and foreign database snapshots | PASS | None |
| O-01 | Last active owner cannot be removed, demoted, suspended, revoked, or made inactive | Tenant use case and HTTP membership update | `services/api/tests/test_owner_concurrency.py` | `test_last_owner_demotion_and_removal_are_rejected`; `test_last_owner_role_status_change_is_rejected_without_partial_mutation`; `test_http_rejects_demotion_and_suspension_of_last_owner` | C1 | Direct use case and HTTP checks preserve the sole owner; no partial role/status mutation | Persisted membership and audit state | PASS | None |
| O-02 | Concurrent removal, demotion, and ownership transfer preserve exactly one active OWNER | Tenant use cases with independent MySQL sessions | same | `test_last_owner_demotion_removal_and_concurrent_changes_preserve_owner`; `test_concurrent_owner_transfer_and_member_removal_preserve_one_owner`; `test_competing_ownership_transfers_serialize_with_independent_sessions`; `test_concurrent_valid_transfer_and_member_demotion_preserve_one_owner`; `test_concurrent_competing_owner_demotions_leave_one_owner` | C1 | Thread barriers synchronize contenders; rejected/successful outcomes and final owner invariant asserted | MySQL role/status queries after concurrent commits | PASS | None |
| A-01 | Registration, login success/failure, logout, organization and membership events are persisted with safe scoped metadata | Authentication and tenant mutation routes | `services/api/tests/test_audit_security.py` | `test_mandatory_audit_events_exist_after_real_http_operations`; `test_membership_and_ownership_audit_events_exist` | C1 | Real HTTP operations; actor, target, organization, source, timestamp and metadata assertions; secret fields excluded | Persisted MySQL audit rows | PASS | None |
| A-02 | Refresh-token replay records reuse audit and revokes the token family | `POST /api/v1/auth/refresh` | same | `test_refresh_reuse_audit_event_exists_after_real_http_replay` | C1 | Rotation then replay through HTTP; exactly one new reuse audit record and revoked session/family | Persisted audit, session, and refresh rows | PASS | None |
| A-03 | Explicit session deletion revokes session and refresh family with an audit record | `DELETE /api/v1/auth/sessions/{id}` | same | `test_http_session_deletion_commits_revocation_and_audit_together` | C1 | Database verifies revocation and matching audit event | Persisted MySQL state | PASS | None |
| S-01 | Logout of session A does not revoke session B | Login/logout/session endpoints | `services/api/tests/test_independent_sessions.py` | `test_independent_sessions_logout_a_and_keep_b_valid` | C1 | Separate clients and token session IDs; A revoked, B access and refresh family remain valid | HTTP responses plus database session/token rows | PASS | None |
| S-02 | Session B refresh rotates during a Redis connection outage after A logout; old B token replay is rejected | Refresh/logout endpoints | same | `test_session_b_refresh_rotation_and_replay_after_session_a_logout` | C1 and C5 | Redis connection failure is simulated by an unreachable hostname in development; B remains valid, refresh rotates, old token replay receives 401 and revokes its family | HTTP responses and persisted family state | PASS (development fail-open) | Redis service itself was not stopped for this test |
| R-01 | Rate limit service outage fails open in development and closed with 503 in production | Auth rate-limit dependency and login route | `services/api/tests/test_http_security.py` | `test_rate_limit_backend_outage_fails_open_or_closed` | C1 | HTTP request with unreachable Redis hostname: development proceeds to invalid-credentials 401; production returns 503 | HTTP response from real Redis client connection failure | PASS | Deployment-specific Redis outage drill not performed |
| R-02 | Redis counters are isolated by route, expire, and are shared across actual API processes | Redis-backed auth limiter | same | `test_auth_rate_limit_keys_are_isolated_and_expire`; `test_rate_limit_is_shared_by_two_api_processes` | C1 | Real Docker Redis; route-specific keys/TTL verified; two Uvicorn processes share threshold 1→2 | Redis key values/TTL and process HTTP responses | PASS | None |
| H-01 | Refresh/logout CSRF and Origin validation; cookie scope, HttpOnly, SameSite, Secure mode; credentialed CORS allowlist | Auth routes, middleware, cookies | `services/api/tests/test_http_security.py`; `services/api/tests/test_logout_revocation.py` | `test_refresh_csrf_matrix_rejects_missing_or_mismatched_values`; `test_logout_revokes_access_session_and_refresh_family`; `test_secure_auth_cookie_attributes_when_secure_mode_enabled`; `test_credentialed_cors_allows_csrf_header_for_trusted_origin` | C1 | Missing/mismatched CSRF and untrusted Origin rejected; logout clears refresh at `/api/v1/auth` and CSRF at `/`; CORS permits trusted origin and CSRF header only; Secure attribute verified when enabled | HTTP status/headers and cookie attributes | PASS (local behavior) | Does not establish a production TLS certificate/domain |
| W-01 | Browser auth restoration, organization creation/switch, member add/remove, unauthorized mutation, logout | React app + API | `apps/web/tests/dashboard.spec.ts` | `authenticated dashboard, organizations, and logout work` | C2 | Real browser completes registration/login, reload restoration, organization switching, member management, unauthenticated mutation denial, and logout | Playwright browser run | PASS | None |
| D-01 | Alembic upgrade/downgrade/re-upgrade/drift on isolated schema | MySQL schema `phase11_acceptance` | Migration `20261201_0003_membership_inactive_states.py` | Alembic lifecycle commands | C3 | Head 0003 → downgrade 0002 → upgrade 0003; `alembic check` reports no new operations | Alembic revision output | PASS | Schema retained; only acceptance rows cleared before downgrade |
| D-02 | Compose health, internal Redis, and local HTTP smoke routes | Docker Compose | Compose services and health routes | Docker smoke commands | C4 | Six services healthy; Redis PONG; Redis has no published host port; seven API/MCP/web endpoints return 200 | Compose status, Redis reply, curl status codes | PASS | Local container environment only |
| P-01 | Production TLS certificate/domain and live credentialed CORS configuration | Production deployment boundary | Not present in repository runtime | N/A | Not run | No production host/certificate/domain supplied | No deployment evidence | NOT VERIFIED (excluded from local closure) | Requires an actual production deployment; local acceptance does not claim this evidence |

## Command ledger and actual outcomes

**C1 — Full backend suite, Python 3.12 in API container.** Test execution was against Docker MySQL schema `phase11_acceptance`, with real Docker Redis. The per-minute limit was raised for unrelated suite operations; the rate-limit tests override it explicitly to exercise the real threshold.

```text
docker compose exec -T -e PYTHONPATH=/app -e DATABASE_NAME=phase11_acceptance -e AUTH_RATE_LIMIT_PER_MINUTE=10000 api python /tmp/phase11_runner.py /app/packages/backend/tests /app/services/api/tests /app/services/mcp/tests /app/services/worker/tests
329 passed, 12 warnings in 189.18s
```

**C2 — Browser E2E.** A temporary API container used port 8003 and `DATABASE_NAME=phase11_acceptance`; a temporary Vite server used port 5174. CORS and trusted Origin were scoped to `http://127.0.0.1:5174` for this run. Both temporary processes were stopped afterward.

```powershell
docker compose run --rm --no-deps -p 127.0.0.1:8003:8000 -e DATABASE_NAME=phase11_acceptance -e AUTH_RATE_LIMIT_PER_MINUTE=1000 -e API_CORS_ORIGINS=http://127.0.0.1:5174 -e CSRF_TRUSTED_ORIGINS=http://127.0.0.1:5174 api
$env:VITE_API_BASE_URL='http://127.0.0.1:8003'; npm run dev -- --host 127.0.0.1 --port 5174
$env:E2E_WEB_PORT='5174'; $env:E2E_API_BASE_URL='http://127.0.0.1:8003'; npm run test:e2e -- --reporter=list
1 passed (6.0s), exit 0
```

**C3 — Migration lifecycle and code quality.**

```text
docker compose exec -T -e DATABASE_NAME=phase11_acceptance api python -m alembic current
20261201_0003 (head)
docker compose exec -T -e DATABASE_NAME=phase11_acceptance api python -m alembic downgrade -1
20261201_0003 -> 20261201_0002
docker compose exec -T -e DATABASE_NAME=phase11_acceptance api python -m alembic current
20261201_0002
docker compose exec -T -e DATABASE_NAME=phase11_acceptance api python -m alembic upgrade head
20261201_0003 -> head
docker compose exec -T -e DATABASE_NAME=phase11_acceptance api python -m alembic check
No new upgrade operations detected.
docker compose exec -T api python -m ruff check --no-cache /app/packages/backend /app/services /app/migrations
All checks passed.
docker compose exec -T api python -m ruff format --check --no-cache /app/packages/backend /app/services /app/migrations
76 files already formatted.
docker compose exec -T api python -m mypy /app/packages/backend
Success: no issues found in 32 source files
```

The first broad Ruff scan found one unused import in `services/api/tests/test_tenant_role_matrix.py`; it was removed, after which the full lint and format checks passed. Mypy was installed in the running test container at the project-pinned version 1.16.0. Host Python 3.12 was unavailable, so Python checks ran under the repository's Python 3.12 API container.

**C4 — Frontend, Docker and smoke checks.**

```text
cd apps/web && npm test
3 passed
cd apps/web && npm run lint
passed
cd apps/web && npm run typecheck
passed
cd apps/web && npm run build
passed
docker compose ps
api, mcp, mysql, redis, web, worker: healthy
docker compose exec -T redis redis-cli PING
PONG
docker compose config -q
passed
$urls = @('http://127.0.0.1:8002/health','http://127.0.0.1:8002/ready','http://127.0.0.1:8002/api/v1/health','http://127.0.0.1:8002/api/v1/health/dependencies','http://127.0.0.1:8002/docs','http://127.0.0.1:8001/health','http://127.0.0.1:5173/'); foreach ($url in $urls) { $status = curl.exe -sS -o NUL -w '%{http_code}' $url; "{0} {1}" -f $status,$url }
200 for all seven endpoints
```

**C5 — Session outage follow-up.** After extending the independent-session test to issue Session B's refresh request while the development rate-limit backend is unavailable, the complete independent-session module was rerun:

```text
docker compose exec -T -e PYTHONPATH=/app -e DATABASE_NAME=phase11_acceptance -e AUTH_RATE_LIMIT_PER_MINUTE=10000 api python /tmp/phase11_runner.py /app/services/api/tests/test_independent_sessions.py
2 passed, 6 warnings in 3.48s
```

The existing role-matrix module was also rerun after its unused-import cleanup:

```text
docker compose exec -T -e PYTHONPATH=/app -e DATABASE_NAME=phase11_acceptance -e AUTH_RATE_LIMIT_PER_MINUTE=10000 api python /tmp/phase11_runner.py /app/services/api/tests/test_tenant_role_matrix.py
9 passed, 5 warnings in 6.90s
```

The only unsuccessful commands during this continuation were runner setup issues (missing container `PYTHONPATH`, flattened copied test paths, and disabled pytest `importlib` mode), one selector ambiguity in the first browser attempt, and an obsolete PowerShell `Invoke-WebRequest` option. They were corrected; none produced failing acceptance assertions in the final runs. The full backend run and final browser run both exited 0.

## Acceptance decision

**APPROVED — PHASE 1.1 SECURITY ACCEPTANCE COMPLETE**

All locally testable Phase 1.1 requirements above passed against current source. Production TLS/domain and live deployment CORS remain explicitly **NOT VERIFIED** because no production deployment evidence is available. No Phase 2 work was started.
