# NexaBI - rules for contributors (and coding assistants)

Product: numbers come only from the user's data via the BI engine; never mock data, never auto-create KPIs from column
names (KPIs from an explicit template mapping are fine), never modify original Excel files, never expose private
dashboards without explicit sharing, never silently delete user data, never require an AI key.
Layers: route -> service -> repository -> model. Errors are `AppError` subclasses. Schema changes only through new
Alembic revisions (latest 0018). Files only through `StorageService`. Every guarded route needs a `RULES` entry in
`api/guard.py` (deny by default); audited routes go in `services/audit_log.AUDITED`. Keep SQLite/PostgreSQL portable.
Frontend: HTTP only through `lib/api-client.ts`; strict TypeScript. Checks: `pytest`, `npx vitest run`, `npm run lint`,
`npm run format:check`, `npx tsc -b`, `npm run build`. Never write API keys to files in git or to the chat.
