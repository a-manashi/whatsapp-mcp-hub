# WhatsApp MCP Hub

WhatsApp MCP Hub is a local-first, multi-tenant SaaS foundation for future authorized WhatsApp operations exposed to MCP-compatible AI clients.

## Phase 0
Phase 0 provides React/Vite, FastAPI, shared backend boundaries, SQLAlchemy/Alembic, MySQL, Redis, Celery, an MCP health boundary, Docker Compose, tests, and documentation. It does not implement WhatsApp integrations, authentication, billing, MCP tools, or messaging.

## Quick start
```powershell
Copy-Item .env.example .env
py -3.12 -m pip install -r requirements.lock
py -3.12 -m pip install --no-deps -e .
docker compose up -d --build
alembic upgrade head
```

Open http://localhost:5173, http://localhost:8002/docs, and http://localhost:8001/health.

Use `make help` for the available commands.
