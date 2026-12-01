import type {Database, HostPrincipal, Preview, CommitRequest, CommitReceipt, RosterRead} from "./contracts.ts";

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
  /** This method is for a trusted approver surface, never a model tool. */
  approve(importId: string, planHash: string): Promise<{approvalId: string}> {
    return this.invoke("SELECT school_meals.approve_roster($1,$2,$3,$4) AS value",
      [id(importId), hash(planHash)]);
  }
  commit(request: CommitRequest): Promise<CommitReceipt> {
    return this.invoke("SELECT school_meals.commit_roster($1,$2,$3,$4,$5,$6) AS value",
      [id(request.importId), hash(request.planHash), id(request.approvalId), key(request.idempotencyKey)]);
  }
  read(versionId: string): Promise<RosterRead> {
    return this.invoke("SELECT school_meals.read_roster($1,$2,$3) AS value", [id(versionId)]);
  }
}
