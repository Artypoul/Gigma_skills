# School Meals — local SQLite synthetic service

The owner selected SQLite instead of PostgreSQL. Node.js 22.16+ uses its built-in
`node:sqlite` (experimental in Node 22). One database file, WAL, foreign keys,
FULL synchronous writes, bounded busy timeout and BEGIN IMMEDIATE transactions.
There are no runtime npm dependencies or remote DB services.

Tests require Python 3 for the real synthetic XLSX fixtures. Set the absolute
interpreter path before running the checks from this directory:

```bash
export SCHOOL_MEALS_TEST_PYTHON="$(command -v python3)"
npm ci --ignore-scripts && npm run check && npm test
```

On PowerShell, set `$env:SCHOOL_MEALS_TEST_PYTHON = (Get-Command python).Source`
and run the same npm commands individually. No pip dependencies are required.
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
notifications/initialized, tools/list, tools/call and ping. Typed tools
cover source discovery, registered roster/month sources, trusted evidence,
scoped run state, resumable readback, paginated reads and idempotent commit.
The trusted local admin can also register a complete synthetic pupil list
without XLSX; the agent still stages it and uses independent approval. Approval is deliberately not a model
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

## Export to a registered synthetic copy

The host may inject ExportService into the local MCP dispatcher; export tools are
not advertised by the unconfigured stdio entrypoint. A trusted synthetic
host config can enable registered local XLSX copies. A separate target allowlist,
forbidden-source IDs, explicit template cell mapping, verified journal, exact
snapshot hash and independent approval are required. The durable SQLite lock
is acquired before the provider preflight, and an effect-unknown intent is
committed before external dispatch. A lost response retains the lock; no blind
retry is performed. A separate trusted approver must confirm that the previous
provider request settled before readback recovery. Unrelated cells, formulas,
structure, actual totals and the stored report are verified after write.
Google batchUpdate writes only userEnteredValue; the real write credential must
be scoped to copies. The optional XLSX writer patches only a narrow basic
worksheet subset on a registered copy using an atomic same-directory replace;
protected, drawing/table or extension-bearing edited sheets are rejected; edits inside merged ranges are rejected while unaffected merged headings are preserved.
No formula is replaced or evaluated. Real Google writes, human-edit races,
crash-proof external settlement, full official templates, and production
privacy/authorization are not certified by these synthetic tests.

## Local host and backup

See [local-runbook](docs/local-runbook.md) for private host configuration,
trusted administration, registration of synthetic XLSX sources/copies, separate
approval, native stdio client configuration and SQLite backup/recovery. The
optional Dockerfile is non-root and local stdio only; its build and native
marketplace installation have not been verified. No production deployment.

Trusted register-meal-evidence creates a revision of a verified monthly
snapshot from explicit evidence updates without recapturing XLSX. The base
must still be current at staging and commit; earlier journals remain immutable.
The MCP get_class_summary tool aggregates verified cells by dated membership
and checks its totals against the existing canonical report.

Schema 5 binds canonical XLSX paths and file IDs to source/copy roles across
host restarts. The legacy environment-only stdio startup now uses the same
private database checks as the configured host. Large JSON reports can use
ordered report parts, with capacity checked before external dispatch.

Export plans also bind the period revision current when they are prepared.
An intervening journal revision makes the plan stale before dispatch, including
when it arrives during the provider read. A freshly prepared plan may still
explicitly select a historical journal. Completed-operation retries retain their
original receipt; unsettled operations retain their recovery path.

### MCP transport and recovery feedback

The legacy stdio dispatcher now validates the initialization shape and bounds
UTF-8 frames before parsing. For negotiated 2025-06-18 or 2025-11-25 it exposes
structuredContent and object outputSchema, retaining the text representation
for older clients. get_import_issues returns paginated redacted staged issues.
Error results distinguish no approved-data effect, committed verification
pending, and unknown write effects; only retry when the recovery instruction
permits it. This is not a complete SDK migration or cancellable worker system.

Local XLSX copy writes retain an exact pre-write .school-meals-recovery-*.bak
in the target directory and sync durable content before replacement. The
trusted administrator must keep the target directory private/exclusive to
the service, close Excel and other editors, and manage backup retention.
This is not a portable atomic CAS against arbitrary external writers.

### Local source folder (synthetic only)

Configure xlsx.sourceFolders with trusted absolute roots, then use
list_local_folders, scan_local_folder, get_folder_scan,
select_attendance_files, get_file_selection and get_selection_coverage.
Schema 6 keeps immutable scoped technical drafts. Selection checks class/date
coverage, not individual attendance. Only literal full ISO date headers
and explicit class fields or preceding "Класс: ..." headings are proposed.
Unknown structures, duplicate candidates, unsupported formats and unassigned
pupil-days are shown, never inferred. Files are chosen by content, not names.
A trusted admin reviews and registers the exact selection before the existing
prepare/approve/commit flow. Source folders must not contain output copies,
database or backups. Scans are bounded and synchronous in this iteration.
See the runbook for the synthetic-only contract and remaining limitations.

Trusted register-folder-roster registers a reviewed roster-candidate directly
from an immutable scan, without adding a per-file host registration. The
folder batch accepts explicitly reviewed per-file legends as needed. Corrupt
and unsupported Excel exclusions are tied to the exact bounded file digest.

Schema 7 adds immutable source registration order. Uncommitted older captures
of the same source key and scope cannot replace a newer capture, and an older
capture from another key cannot supersede a newer approved exact-scope
revision. Previously committed receipts remain replayable; evidence decisions
keep their existing verified-head contract. Registration order is not a
claim about the date of the underlying document. Journal pages reuse one
complete verified readback rather than rereading the entire grid twice.
get_service_health reports scoped DB readiness. Bounded queued requests can
be cancelled with notifications/cancelled before dispatch. Running synchronous
work and durable in-flight effects are not forcibly cancelled.
