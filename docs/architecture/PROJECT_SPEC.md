# Project Specification

WhatsApp MCP Hub is a local-first, multi-tenant SaaS foundation for connecting authorized WhatsApp accounts and exposing approved operations to AI clients through an MCP server.

## Users and workspaces
Future workspaces will own WhatsApp accounts, permissions, conversations, MCP clients, automation configuration, and usage records. Phase 0 contains placeholder navigation only.

## Planned providers
- Official Meta WhatsApp Cloud API.
- A separately investigated QR-linked provider adapter, only through a compliant and authorized path.

## AI clients
The intended MCP-compatible clients include ChatGPT, Claude, Cursor, and VS Code.

## Scope boundaries
Phase 0 implements only the project foundation, health APIs, infrastructure, database metadata, worker ping task, MCP health boundary, and a dashboard shell. Authentication, tenancy, providers, messaging, MCP tools, OAuth, automation, and billing are future phases.
