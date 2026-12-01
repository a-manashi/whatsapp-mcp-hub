# Security

## Phase 0 implementation
- Pydantic environment settings and startup validation.
- Restricted CORS configuration.
- Request correlation IDs.
- JSON/text logging with secret-safe application fields.
- Generic error responses.
- Internal Docker service networking.
- Redis is internal-only; MySQL is published on loopback only for local development.
- No WhatsApp credentials or frontend secrets.
- Non-root application container users where practical.

## Future requirements
Tenant isolation must be enforced at the data-access boundary, never trusted from client identifiers. Authentication will use short-lived credentials and server-authoritative authorization. OAuth, WhatsApp provider credentials, and webhook secrets require encryption at rest, scoped permissions, least privilege, and rotation. Webhook payloads require provider-specific signature validation. MCP tools require account-level permission checks. Sensitive payloads must be excluded from logs and traces. Backups require encryption and retention controls.
