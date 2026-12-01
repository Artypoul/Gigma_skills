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
boundary, not a deployed marketplace MCP server or production file importer. Trusted synthetic workbook adapters are described below. The local synthetic stdio server is implemented; see below.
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

## Trusted workbook ingestion (synthetic only)

`GoogleSheetsReader` captures complete allowlisted sheet grids via the Sheets v4
read API. A host-supplied read-only credential and selected sheet IDs are required.
The provider fixture tests cover sparse grids and separate metadata reads; no
live Google account has been used. Multi-request Sheets reads are not atomic.
`XlsxReader` is an optional read-only standard-library Python 3 helper (absolute
executable and registered file path). It reads real OOXML ZIPs with bounds,
retains source raw/cached values, formulas, hidden rows and basic structure,
and rejects macros, external links, oversized or malformed files. It does not
execute formulas or write files. The dependency is optional for stdio; no pip
packages are required. The fixture test actually opens a synthetic XLSX.

`rosterFromWorkbook` and `attendanceFromWorkbook` map semantic headers, explicit
blocks and full dates, independently enumerate all selected physical rows,
reject unclassified nonblank rows, preserve blank/hidden rows and repeat headers.
A host-reviewed identity mapping is retained with the immutable source; exact
stable identity and class constraints are rechecked on commit. This is a narrow
supported adapter contract, not unrestricted Excel/Google import or permission
to handle real pupil data. Source bytes/structures must remain local and synthetic.
