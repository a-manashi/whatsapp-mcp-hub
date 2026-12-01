# MCP Specification

Phase 0 establishes an independent MCP HTTP service with `/health` only. The MCP service imports shared backend packages but not REST API routes.

Future implementation will use Streamable HTTP transport, OAuth authorization, a tool registry, explicit tool permissions, account-level authorization, and AI-client compatibility. Tool calls will invoke shared application services rather than provider or database logic in route/transport code.
