import type {Database, HostPrincipal, Preview, CommitRequest, CommitReceipt, RosterRead, StagedRoster} from "./contracts.ts";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const digest = /^[0-9a-f]{64}$/;
function id(value: string): string {
  if (typeof value !== "string" || !uuid.test(value)) throw new Error("INVALID_ID");
  return value;
}
function hash(value: string): string {
  if (typeof value !== "string" || !digest.test(value)) throw new Error("INVALID_PLAN_HASH");
  return value;
}
function key(value: string): string {
  if (typeof value !== "string" || !/^[A-Za-z0-9_-]{1,128}$/.test(value)) throw new Error("INVALID_IDEMPOTENCY_KEY");
  return value;
}

/**
 * Internal application service, NOT an MCP server. The host must authenticate
 * the principal before constructing this instance. SQL rechecks school roles,
 * per-source access and approval at each operation. No file/URL or SQL input.
 */
export class SyntheticRosterService {
  private readonly actor: string;
  private readonly school: string;
  private readonly db: Database;

  constructor(db: Database, principal: HostPrincipal) {
    this.db = db;
    this.actor = id(principal.actorId);
    this.school = id(principal.schoolId);
  }
  private async invoke<T>(sql: string, params: unknown[]): Promise<T> {
    const result = await this.db.query(sql, [this.school, this.actor, ...params]);
    const row = result.rows[0];
    if (result.rows.length !== 1 || !row || row.value === null ||
        typeof row.value !== "object" || Array.isArray(row.value)) {
      throw new Error("INVALID_DATABASE_RECEIPT");
    }
    return row.value as T;
  }
  prepare(sourceVersionId: string): Promise<Preview> {
    return this.invoke("SELECT school_meals.prepare_roster($1,$2,$3) AS value", [id(sourceVersionId)]);
  }
  /** Explicit internal preview for review; prepare returns aggregates by default. */
  getPreview(importId: string): Promise<StagedRoster> {
    return this.invoke("SELECT school_meals.read_staged_roster($1,$2,$3) AS value", [id(importId)]);
  }
  /** This method is for a trusted approver surface, never a model tool. */
  approve(importId: string, planHash: string): Promise<{approvalId: string}> {
    return this.invoke("SELECT school_meals.approve_roster($1,$2,$3,$4) AS value",
      [id(importId), hash(planHash)]);
  }
  commit(request: CommitRequest): Promise<CommitReceipt> {
    const importId = id(request.importId);
    const planHash = hash(request.planHash);
    const approvalId = id(request.approvalId);
    const retryKey = key(request.idempotencyKey);
    return this.getPreview(importId).then(async staged => {
      if (staged.planHash !== planHash) throw new Error("PLAN_HASH_MISMATCH");
      const receipt = await this.invoke<CommitReceipt>("SELECT school_meals.commit_roster($1,$2,$3,$4,$5,$6) AS value",
        [importId, planHash, approvalId, retryKey]);
      // The write may already have committed when readback fails. Retry only
      // with the same idempotency key and payload; never invent a new write.
      try {
        const observed = await this.read(id(receipt.versionId));
        verifyReadback(staged, receipt, observed);
        return receipt;
      } catch {
        throw new Error("COMMIT_READBACK_UNVERIFIED: retry with the same payload and idempotency key");
      }
    });
  }
  read(versionId: string): Promise<RosterRead> {
    return this.invoke("SELECT school_meals.read_roster($1,$2,$3) AS value", [id(versionId)]);
  }
}

function verifyReadback(staged: StagedRoster, receipt: CommitReceipt, actual: RosterRead): void {
  if (!Array.isArray(staged.entries) || !Array.isArray(actual.entries) ||
      staged.entries.length === 0 || staged.entries.length !== actual.entries.length ||
      actual.versionId !== receipt.versionId || actual.version !== receipt.version ||
      !Number.isSafeInteger(receipt.version) || receipt.version < 1 ||
      actual.status !== receipt.status || actual.rows !== receipt.rows ||
      actual.unresolved !== receipt.unresolved || actual.rows !== staged.entries.length) {
    throw new Error("READBACK_MISMATCH");
  }
  const seen = new Set<string>();
  const students = new Set<string>();
  let unresolved = 0;
  for (let i = 0; i < staged.entries.length; i++) {
    const expected = staged.entries[i];
    const row = actual.entries[i];
    if (!expected || !row || typeof row.rowKey !== "string" || seen.has(row.rowKey) ||
        row.rowKey !== expected.rowKey || row.position !== expected.position ||
        row.rawName !== expected.rawName || row.rawClass !== expected.rawClass ||
        row.issue !== expected.issue) throw new Error("READBACK_MISMATCH");
    seen.add(row.rowKey);
    if (row.issue !== null) {
      unresolved++;
      if (row.studentId !== null) throw new Error("READBACK_MISMATCH");
    } else {
      if (!row.studentId || !uuid.test(row.studentId) || students.has(row.studentId) ||
          (expected.knownId !== null && row.studentId !== expected.knownId)) throw new Error("READBACK_MISMATCH");
      students.add(row.studentId);
    }
  }
  if (actual.unresolved !== unresolved ||
      actual.status !== (unresolved ? "partial" : "approved")) throw new Error("READBACK_MISMATCH");
}
