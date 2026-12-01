/** Synthetic-only service boundary. Identity comes from a trusted host, not tool arguments. */
export type Role = "operator" | "approver" | "reader";
export interface HostPrincipal {
  readonly actorId: string;
  readonly schoolId: string;
}
export interface Database {
  query(sql: string, values: unknown[]): Promise<{rows: Record<string, unknown>[]}>;
}
export interface Preview {
  status: "staged" | "committed";
  importId?: string;
  planHash?: string;
  versionId?: string;
  rows?: number;
  unresolved?: number;
  issues?: Record<string, number>;
}
export interface CommitReceipt {
  versionId: string;
  version: number;
  status: "approved" | "partial";
  rows: number;
  unresolved: number;
}
export interface CommitRequest {
  importId: string;
  planHash: string;
  approvalId: string;
  idempotencyKey: string;
}
export interface RosterRead extends CommitReceipt {
  entries: Array<{rowKey: string; position: number; rawName: string | null;
    rawClass: string | null; studentId: string | null; issue: string | null}>;
}

export interface StagedRoster {
  planHash: string;
  entries: Array<{rowKey: string; position: number; rawName: string | null;
    rawClass: string | null; knownId: string | null; issue: string | null}>;
}
