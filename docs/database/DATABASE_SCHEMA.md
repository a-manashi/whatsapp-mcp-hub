# Database Schema

MySQL 8.4 is the local database engine. The initial schema contains `system_metadata`, infrastructure metadata for configuration and migration-sensitive values.

Columns:
- id: signed integer primary key
- key: varchar(255), unique
- value: text
- created_at and updated_at: UTC aware timestamps

Future tenant-owned entities will include tenant/workspace identity in ownership keys and server-enforced tenant predicates. Future providers, accounts, conversations, contacts, messages, OAuth clients, permissions, and usage records are outside Phase 0.

All schema changes use Alembic. Migrations run from the repository root and read environment-based database settings. Migration downgrade testing must use an isolated database.
