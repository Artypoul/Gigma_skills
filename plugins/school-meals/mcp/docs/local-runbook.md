# Local School Meals synthetic operator runbook

Status: test-only SQLite MCP. Do not import real pupil data or real school
credentials. The platform does not require PostgreSQL, a DB service or an HTTP
listener. Node 22.16+ (node:sqlite is experimental), optional Python 3 for XLSX.
Keep the active DB, WAL, SHM, config, sources, copies and backups in a private
local directory. On POSIX use mode 0700 directories, 0600 files. On Windows
configure restrictive filesystem ACLs. Never put this data under Git, a shared
cloud sync folder, or network drive. Separate operator/approver OS identities
or a trusted host must enforce principal selection; the demo config is not
production authentication.

## Start

From plugins/school-meals/mcp run npm ci --ignore-scripts and npm test (the
XLSX tests require SCHOOL_MEALS_TEST_PYTHON as an absolute Python path).
Create a private JSON config OUTSIDE the repository, e.g.:

~~~json
{
  "syntheticOnly": true,
  "database": "/private/school-meals/school.sqlite",
  "school": "synthetic-school",
  "actor": "synthetic-operator",
  "backupDirectory": "/private/school-meals/backups",
  "xlsx": {
    "pythonExecutable": "/usr/bin/python3",
    "sources": [{"id":"roster-source","path":"/private/school-meals/roster.xlsx"}],
    "copies": [{"id":"copy-target","path":"/private/school-meals/copy.xlsx"}],
    "forbiddenPaths": []
  }
}
~~~

Use actual absolute platform paths; on Windows JSON escape backslashes.
The sources and copies must already exist and must be synthetic. Never list
the same physical path or ID in sources and copies. The backup directory must
exist. Set SCHOOL_MEALS_HOST_CONFIG to this absolute config path in the
trusted host environment.

## Trusted administration

Run npm run admin -- COMMAND, supplying the JSON request on stdin. These
commands are NOT exposed to the model. The same DB is used by separate
operator and approver host configs; actor/school are not MCP arguments.

| Command | Required JSON fields |
|---|---|
| init | actors [{actor,role}], year, start, end |
| register-academic-year | year, start, end (separate approver; no overlap) |
| register-roster | fileId, mappingVersion, mapping, scope {year,category,mealType,start,end}, actors |
| register-roster-list | sourceKey, sourceRef, scope {year,category,mealType,start,end}, students [{name,class,optional rowKey, optional namespace + externalId}], actors; optional identityDecisions/membershipDecisions |
| register-month | fileId, mappingVersion, mapping, scope {rosterId,start,end,calendar,attendanceDrivesMeal,attendanceRuleRef,optional control/facts/corrections/forecasts}, actors |
| register-month-batch | files [{fileId,mappingVersion,mapping}], shared monthly scope, actors |
| register-meal-evidence | baseJournalId, sourceRef, updates (mealFacts/corrections/calendar upserts by pupil+date; forecasts by date; control replacement or null; attendanceDrivesMeal/attendanceRuleRef), actors |
| preview-import | importId |
| approve-import | importId, planHash |
| register-copy | fileId, template, actors |
| approve-export | planId, planHash |
| recover-export | operationId, settled, receipt |
| backup | name (unique *.sqlite) |

Mapping is based on actual header labels and explicit blocks, never globally
hardcoded column numbers. See workbook.mjs and integrations.test.mjs for
the synthetic mapping and full-date examples. Calendar, legend, identities
and evidence are trusted input, not guesses. Source versions are immutable.
Template mapping contains exact sheetId/row/column plus semantic kind daily,
student, date, total, report, student-name, student-class, optional student-id,
and date-header. Every daily/student field must be on the physical row
identified by both name and class anchors; indistinguishable name/class
pairs require a namespaced student-id anchor. Every daily/date metric
must reference its date-header by headerRow in the same sheet/column.
A date header accepts an ISO date, explicitly configured serial=true,
or a day-of-month with monthCell {row,column} containing exact YYYY-MM.
Anchors are read-only and independently checked against the roster/dates.
Every non-excluded logical day and every student's absence/visit totals
must be representable, and one report cell is required. Existing nonblank
daily conflicts are blocked unless an individual approved correction
authorizes the change; unknown totals cannot clear a populated total.
Legacy staged plans without contract 2 are blocked before dispatch; use
a newly registered anchored copy and fresh approval. Recovery of previously
dispatched operations still follows their original stored evidence.
See store.test.mjs for an executable example.

## Native MCP client configuration (manual, not marketplace activation)

Use the client's stdio server settings with the absolute Node executable,
absolute path to src/server.mjs and host-config environment. For example:

~~~json
{
  "mcpServers": {
    "school-meals-synthetic": {
      "command": "/absolute/path/to/node",
      "args": ["/absolute/Gigma_skills/plugins/school-meals/mcp/src/server.mjs"],
      "env": {
        "SCHOOL_MEALS_HOST_CONFIG": "/private/school-meals/operator.local.json"
      }
    }
  }
}
~~~

Discovery/list/call is tested in a subprocess. Actual native marketplace
installation is a separate acceptance gate; the existing manifests remain
unchanged. No real-data use, remote HTTP endpoint, or OAuth deployment.
XLSX copy tools are exposed only if the trusted config registers copies.
Google reader/writer are injectable adapters tested with mocked HTTP;
live authorization and authorized copy E2E are not certified.

## Recovery

For a manually provided synthetic list, the trusted operator uses register-roster-list with the fields above. This captures a complete roster version, not an append to the last roster. The model calls list_sources(kind: roster), prepare_roster_import(sourceVersionId), then commit_import only after separate trusted approval. list_sources also discovers month captures. Repeating identical registration and ACL returns the same source ID; changing ACL on the same immutable revision is rejected. Repeated prepare with the same actor/base/hash reuses the staged import ID.
   
Re-run an import with EXACT same request and key if readback was unverified, or call verify_import(importId) as its original operator to resume verification of the committed version without creating a new one. get_run and prepare report verification-pending for a durable but unverified monthly journal.
An export with effect_unknown must not be blindly retried or unlocked. Check
the operation state, establish provider request settlement through the trusted
operator channel, then have a separate approver run recover-export. If mixed
or unexpected, leave locked for manual reconciliation. A receipt is trusted
host evidence, not proof merely because a string exists; no model tool can
approve or recover.

Back up via the SQLite backup API, not raw copying the active WAL database.
The backup is reopened read-only, integrity/foreign keys/schema checked.
To restore, stop writers, verify the backup in a NEW private directory,
point a separate synthetic config at that copy, and verify registry/journal
readback; do not overwrite the active DB automatically.

## Gates not passed by the synthetic contour

Real-data legal basis/localization, OS/auth isolation, credential scope,
encrypted storage and retention/deletion including backups, native client
installation, live Google read/write, full official templates (protected or extension-bearing XLSX sheets and edits inside merged ranges are rejected), independent technical review and
actual production rollout. Do not mark the PR production-ready on these tests.

A later trusted roster may extend an existing same-class membership/entitlement
by uncovered date intervals only. Conflicting overlapping classes remain
unresolved; an academic year is registered separately by the approver.
The trusted import lookup matches namespaced external IDs before aliases;
a duplicate or wrong-class donor is a conflict, not a forecastable gap.

For an explicitly confirmed class transfer, provide mapping.membershipDecisions:
[{rowKey,segments:[{start,end,class,ref}, ...]}]. Segments must partition the
whole roster interval with no gaps or overlaps; the last class must match
the displayed roster class. A conflicting historical membership cannot be
rewritten. Use stable source IDs or an explicit identity decision to match
donor rows from the earlier class. The admin source version now binds the
physical revision, mapping version and semantic scope; a semester workbook
can be imported for separate months. Legacy captures remain readable;
re-registering an old physical snapshot under the scoped version is a new
synthetic source, so inspect its staged version before approval.

For multiple class workbooks, use register-month-batch with a complete
trusted list of source IDs. Each workbook is independently captured and
mapped; observation addresses include the physical file ID, and every
donor is globally denied as an export target. Input order does not create
another source version. Cross-file duplicate student/day donors remain
conflicts. The MCP tools list_rosters and list_journals discover accessible
version IDs after restart, without pupil names or source credentials.

When an unmatched donor has plausible same-name recipients, candidate
conflict observations retain the original cell reference and never assign
its raw value. A matching candidate conflict blocks factual attendance and
forecasting even if another donor row was successfully matched. Resolve
with a new trusted source/individual correction.

For a verified monthly journal, register-meal-evidence captures the exact
base journal and creates a new immutable source without re-reading donors.
Only explicitly supplied evidence fields are changed; individual facts,
corrections and calendars are upserted by their semantic keys. Use sourceRef
and individual refs from trusted evidence; the admin principal is recorded.
The original operator stages the new source via prepare_meal_evidence,
the separate approver reviews/approves, then commit_import verifies a new
journal revision. A stale base is rejected, so a correction cannot silently
overwrite another already committed correction. get_class_summary reads
the verified grid by actual class at each date, including an explicit
null-class group for unresolved recipients, and checks its totals against
the canonical verified report.

Schema 5 records a global immutable XLSX file ID / canonical path hash / role
binding when the trusted host starts. A previously registered source cannot
become a copy under another ID, and a copy ID cannot be rebound to a different
path. For a v4 database enable copies only with the original known donor
registrations present in trusted host configuration; the system cannot
reconstruct historical filesystem paths from old snapshots. Legacy export
plans without path identity must be re-staged; unsettled legacy operations
remain locked for manual reconciliation. The local trust boundary still
requires exclusive OS access (not protection from an administrator editing
the database or changing files concurrently).
For larger reports, provide a contiguous set of report mappings with part
numbers 1..N on approved copy cells. The JSON is split at at most 30,000
UTF-16 code units; unused slots are cleared and each value is checked on
readback. Concatenate parts in order to recover the exact report. The single
unnumbered report cell is supported for small reports only. Insufficient
capacity or too many changed cells blocks staging before any provider write.


### XLSX integrity hardening

The reader rejects hardlinked/symbolic/reparse-point files, repeated physical
worksheet parts, oversized expanded JSON snapshots, and files whose identity
or metadata changes during a read. Use private, administrator-controlled
local parent directories: these checks are not a guarantee against arbitrary
concurrent filesystem mutation or external Excel processes during export.
Formula caches and spreadsheet errors are not evidence of pupil identity,
class or date anchors. An XLSX export blocks an error cell or a formula with
an absent or nonmatching cached result before writing; the writer does not
recalculate Excel formulas. A conflicting stable-ID observation from another
class blocks reconciliation even if a matching class observation exists.

Array and data-table formulas protect their entire declared range, including
cells that have a cached value or no physical cell element of their own. The
reader records this relationship without inventing a formula expression.
Merged daily cells do not provide independent observations for each student
and date; all members remain incomplete. Merged or formula-derived identity
and date anchors are rejected. Unmapped layout/service merges are retained.
Phonetic annotations in shared or inline strings do not become part of the
cell's identity or header text.

### Import validation and export freshness

The full cafeteria control scope is validated before staging. Missing scope,
invalid dates or units are rejected without creating a monthly journal or
consuming an approval. A structurally valid control for another scope remains
visible as `different-scope`. Confirmed names from earlier registry versions
remain identity evidence after a rename. A later source omitting the stable ID
requires an explicit identity decision instead of creating a duplicate student;
historical rows are never rewritten to achieve this.

Export contract 3 binds the current period revision as well as the selected
journal, target snapshot and exact effects. A new journal revision after
preparation invalidates approval or produces `STALE_JOURNAL` before dispatch,
with no external write. Prepare a new plan and obtain a new approval. Deliberate
historical exports remain supported by selecting the historical journal when
preparing that new plan. Old contract 2 plans must be re-staged; completed
operation retries return the saved result, and already unsettled operations
keep the existing trusted recovery path and target lock.

### Recovery feedback and copy backups

Use get_import_issues with importId, offset, limit for a redacted staging
preview. The trusted administrator can use preview-import for actual source
details. For verification-pending use verify_import; for effect_unknown never
resend a write with a new key: inspect get_export_run and use trusted recovery.
Local writes retain private .school-meals-recovery-*.bak files in the copy
directory, containing exact pre-write bytes. Keep them out of source folders,
Git and sync services; manage retention locally. Before any restore settle
the operation, verify the backup digest and keep the current file separately.
Close all external editors and use a host-exclusive private copy directory.
The backup is not a filesystem compare-and-swap or proof against noncooperating
external edits. Never import real pupil data in this synthetic configuration.

### Local folder-first flow (synthetic)

Set xlsx.sourceFolders to e.g. [{"id":"attendance","label":"Synthetic tables",
"path":"/private/sources","recursive":true}]. Keep DB, backup and output copy
paths outside every source root. sources/copies may be empty arrays. Configure
an absolute Python interpreter. Only configured roots are accessible; no
MCP argument accepts a local path. Symlink/junction and hardlink entries are
not followed. Do not use network, sync or externally modified directories.

1. MCP list_local_folders -> scan_local_folder(rootId) -> get_folder_scan.
2. Select an approved roster using list_rosters, then
   select_attendance_files(scanId, rosterId, start, end). Inspect
   get_file_selection and get_selection_coverage. Coverage is class/date only.
3. Trusted local operator runs review-folder-selection {selectionId} to see
   the actual local manifest, including relative names; do not send it to the
   model. For register-folder-selection supply selectionId, selectionHash,
   reviewRef (local decision reference), scope (exact existing monthly scope
   with calendar, control/evidence), actors, legend {complete,blankIsPresent,
   nIsAbsence,externalIdNamespace if an ID header is present}. Optionally
   fileIds selects a reviewed subset of relevant candidates; excludedRefs
   must explicitly account for every unknown/unsupported/roster candidate.
   Missing coverage/unassigned dates require allowPartial=true. Conflicting
   selected candidates or incomplete traversal block registration.
4. Existing prepare_attendance_import -> independent approve-import ->
   commit_import -> verify_import remains mandatory. Repeated registration
   of identical selection/evidence is idempotent. A change to the inventory,
   selected bytes or required roster/class dates requires a new selection.
5. Export only to a separately allowed copy outside the source root.

Supported proposals: literal ISO dates, one explicit class column or adjacent
literal class heading, known name/ID headers, repeated blocks, recognized
total rows and blank rows. Numeric serial/day-only headers, mixed/unknown
sheet layouts, ambiguous class spellings and noncanonical official templates
need separate trusted manual mapping. Existing manually registered sources
remain supported; roster-candidate discovery does not auto-register a
benefit list. No automatic exclusion by filename or automatic duplicate
resolution. No real data, portable external-edit CAS, cancellation or native
marketplace activation claim.

For a new roster, use select_roster_file and trusted review-folder-scan
{scanId}, then register-folder-roster {scanId,manifestHash,fileId,reviewRef,
externalIdNamespace,scope,actors,optional mapping}; stage and independently
approve using the original roster flow. For differing attendance legends,
register-folder-selection optionally accepts fileLegends [{fileId,legend}].
Unreadable or oversized Excel files make inventory incomplete; excluded
readable unsupported/corrupt files are bound to their actual digest.

Use get_service_health for scoped schema/WAL/FK readiness. STALE_SOURCE means
an uncommitted earlier capture is superseded; discover and prepare a current
source rather than replaying obsolete input. Legacy committed receipts and
historical reads remain valid. Queued cancellation prevents dispatch; a
running transaction or copy write must settle or go through trusted recovery.
Never infer cancellation of a write from a lost client response.
