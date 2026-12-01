# School Meals MCP — synthetic registry foundation

Iteration 1 is in progress. This package is not yet a discoverable MCP server. It
provides a typed internal service and a PostgreSQL-backed synthetic roster
workflow. No real student data, credentials, Google file IDs, or external
writes are supported. The existing attendance validator remains the only
calculation canon and is not changed here.

## Development

- Node 22.16+ (native TypeScript stripping), TypeScript 5.8.3 for type checks.
- PostgreSQL 16+ with btree_gist, in a disposable UTF-8 test database.
- No npm runtime dependencies yet: the database driver/transport and their
  pinned dependency lock are pending. Do not install an unpinned driver.
- Run npm ci, npm test and npm run typecheck with the stated compiler available.
- On a **fresh disposable database only**:
  `psql -v ON_ERROR_STOP=1 -f src/db/migrations/001_synthetic_roster.sql`
  then `psql -v ON_ERROR_STOP=1 -f tests/integration/roster.sql`.
  The migration is forward-only, transactional and deliberately rejects reruns;
  the SQL regression fixture rolls back. The separate Node integration test inserts
  synthetic data into the disposable database and uses the psql executable as a
  test-only adapter. Run npm run test:integration; never run on production school data.

## Boundaries

The trusted test setup registers synthetic schools, roles, source versions and
source ACLs. The independent physical inventory and classified rows are separate
inputs. The source snapshot is immutable in this sandbox. The SQL preparation
step checks exact inventory coverage, does not mutate the registry and returns
aggregate issues. Only a separate approver can approve an exact plan. Commit
serializes at school scope, checks the base version after the lock, binds the
retry key and creates the version/entries/evidence/audit in a single transaction.
Unresolved rows remain in the version with partial status. The service reads the immutable staged rows before commit, then reads the
persisted version using a separate query and verifies physical row keys, order,
original names/classes, issues, known identities and counters. A failed
readback is not a failed write: retry only with the identical payload and key. Source scope dates are bounded by the academic year; no benefit interval
is inferred outside those dates.

The host must authenticate the principal; neither actor nor school may come from
a model argument. This is not a production auth boundary: SQL functions run with
invoker privileges, and there is no deployed service account, trusted UI receipt,
secret storage, retention policy or external adapter. No real data may enter the
sandbox. No automatic fuzzy identity merge or retroactive membership edits.
Missing IDs on later snapshots may require explicit mapping; that workflow is
not implemented. Source classification and inventory acquisition from actual
files are also not implemented. Locking applies to these application functions;
administrative fixture writes are outside the runtime contract.

## Remaining iteration 1 work

Google Sheets/XLSX adapters with independent enumeration, trusted source
registration/approval and identity resolution, concrete driver, migration
runner, role grants and restart tests. SQL and true competing-commit regression tests
are provided; their execution on PostgreSQL must be confirmed. Later iterations
cover monthly grids, the existing validator, meal reconciliation and safe
export. Do not publish manifests or enable the MCP transport until gates pass.
