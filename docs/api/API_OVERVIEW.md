# API Overview

The REST API uses `/api/v1` for versioned endpoints. `/health` provides liveness and `/ready` provides bounded dependency readiness.

For local development the host URL is `http://localhost:8002`; the container listens on port 8000. Host port 8000 is in use by another local Compose project.

- GET /health
- GET /ready
- GET /api/v1/health
- GET /api/v1/health/dependencies
- Swagger: /docs
- ReDoc: /redoc

Health endpoints distinguish application liveness from MySQL and Redis readiness and must not expose credentials or exception traces. Future errors use a generic error object with a stable code and optional request correlation ID.
