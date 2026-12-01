# School Meals — local SQLite synthetic service

The owner selected SQLite instead of PostgreSQL. Node.js 22.16+ uses its built-in
`node:sqlite` (experimental in Node 22). One database file, WAL, foreign keys,
FULL synchronous writes, bounded busy timeout and BEGIN IMMEDIATE transactions.
There are no runtime npm dependencies or remote DB services.

Run `npm ci --ignore-scripts && npm run check && npm test` in this directory.
The canonical attendance tests remain at ../skills/fill-meal-attendance/scripts/test-validator.cjs.

The trusted local fixture provisioner registers school principals and immutable
source snapshots; the service prepares/approves/commits rosters and monthly
journals. Commit binds approval, actor, scope, snapshot hash, base revision
and retry key; actual SQL readback and the existing validator independently
verify the persisted monthly cells and then report. Registry, monthly results
and source snapshots are historical. Reuse exactly the same idempotency key
after a failed readback. The operator/approver identities are host-supplied, not
model input. All input here must be synthetic. This is not a production auth
boundary, not a Google/XLSX importer, and not a deployed marketplace MCP server. The local synthetic stdio server is implemented; see below.
A duplicate donor is preserved in the source and left unknown in this version,
not selected automatically. Missing calendar or entitlement never means present.

The old PostgreSQL synthetic implementation remains in Git history, not in the
runtime. There is no migration of real data; none was deployed. Do not copy a
running WAL database file without a consistent backup. Real school records,
external connectors, approvals UI, identity correction, privacy/retention,
provider export and marketplace packaging remain gated.

## Local synthetic MCP

Start with `npm start` after provisioning a synthetic database with the trusted
host functions. Set SCHOOL_MEALS_SYNTHETIC=1, SCHOOL_MEALS_DB (absolute file
path), SCHOOL_MEALS_SCHOOL and SCHOOL_MEALS_ACTOR in the host process. The
principal is fixed for the session; no tool argument can override it. The
server uses bounded newline JSON-RPC on stdio and supports initialize,
notifications/initialized, tools/list, tools/call and ping. Seven typed tools
cover registered roster/month sources, trusted evidence, scoped run state,
paginated reads and idempotent commit. Approval is deliberately not a model
tool. The child-process acceptance test actually exchanges protocol messages
with a real SQLite file; this does not prove installation in Claude/Codex.
Remote transport, real provider credentials, file permissions, export and
production auth remain disabled. The host must enforce a trusted OS account,
private data directory and synthetic-only operation; do not share the database.
