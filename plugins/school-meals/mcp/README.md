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
boundary, not a Google/XLSX importer, and not yet a discoverable MCP server.
A duplicate donor is preserved in the source and left unknown in this version,
not selected automatically. Missing calendar or entitlement never means present.

The old PostgreSQL synthetic implementation remains in Git history, not in the
runtime. There is no migration of real data; none was deployed. Do not copy a
running WAL database file without a consistent backup. Real school records,
external connectors, approvals UI, identity correction, privacy/retention,
provider export and packaging remain gated.
