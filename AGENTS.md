# AGENTS.md

## PROJECT RULES
- Read docs/architecture/PROJECT_SPEC.md and docs/architecture/ARCHITECTURE.md before significant changes.
- Preserve the approved monorepo boundaries and service ownership.
- Work in phases; do not implement features belonging to later phases.
- Report changed files, exact commands, results, failures, and known limitations.

## BACKEND RULES
- Use Python 3.12+ with complete type hints.
- Use FastAPI, Pydantic v2, SQLAlchemy 2.x, and maintained APIs.
- Format and lint Python with Ruff; type-check with mypy.
- Keep HTTP concerns out of shared packages.
- Do not duplicate business logic across API, MCP, and worker services.
- Keep route handlers thin and dependencies explicit.
- Avoid circular imports.

## DATABASE RULES
- Use Alembic migrations for every schema change.
- Never manually modify production schemas.
- Use explicit transaction and session lifecycles.
- Store UTC timestamps.
- Design tenant-owned future tables so server-authoritative tenant context is enforced.
- Never run destructive migration tests against an existing database.

## FRONTEND RULES
- Use strict TypeScript.
- Build reusable, accessible components.
- Keep API communication in service modules.
- Never place secrets in VITE_ variables or frontend source.
- Clearly label demonstration data and never present mock activity as live.

## SECURITY RULES
- Never log passwords, tokens, credentials, or secret values.
- Validate untrusted input.
- Enforce authorization server-side.
- Prevent cross-tenant access.
- Never trust client-provided tenant identifiers.
- Keep Redis and MySQL on the internal Docker network.

## TESTING RULES
- Run relevant tests after every change.
- Add focused regression tests for fixes.
- Never weaken tests to obtain a passing build.
- Never claim a command passed unless it was executed.
- Use isolated test databases and clean test state.

## CODEX EXECUTION RULES
- Inspect existing work before editing.
- Create a written plan before substantial changes.
- Implement in small, verifiable steps.
- Stop and report a significant architectural conflict instead of silently changing architecture.
