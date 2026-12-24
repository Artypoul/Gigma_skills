// Public machine-readable recovery advice. Never echo internal errors, paths,
 // input values or stack traces. businessEffect refers to approved journal/copy data.
const rules={
  ACCESS_DENIED:['action_required','none',false,'REQUEST_TRUSTED_ACCESS'],
  APPROVAL_REQUIRED:['action_required','none',false,'REQUEST_INDEPENDENT_APPROVAL'],
  SEPARATE_APPROVER_REQUIRED:['action_required','none',false,'REQUEST_INDEPENDENT_APPROVAL'],
  STALE_PLAN:['stale','none',false,'PREPARE_NEW_IMPORT'],
  STALE_SOURCE:['stale','none',false,'LIST_CURRENT_SOURCES_AND_PREPARE_NEW_IMPORT'],
  STALE_EVIDENCE_BASE:['stale','none',false,'SELECT_CURRENT_JOURNAL'],
  STALE_TARGET:['stale','none',false,'PREPARE_NEW_EXPORT'],
  STALE_JOURNAL:['stale','none',false,'PREPARE_NEW_EXPORT'],
  PLAN_HASH_MISMATCH:['conflict','none',false,'CHECK_PLAN_AND_APPROVAL'],
  IDEMPOTENCY_CONFLICT:['conflict','none',false,'CHECK_ORIGINAL_REQUEST'],
  COMMIT_READBACK_UNVERIFIED_RETRY_SAME_KEY:['verification-pending','committed',true,'VERIFY_IMPORT_OR_RETRY_IDENTICAL_KEY'],
  TARGET_LOCKED:['action_required','unknown',false,'GET_EXPORT_RUN_OR_REQUEST_RECOVERY'],
  TRUSTED_RECOVERY_REQUIRED:['effect_unknown','unknown',false,'REQUEST_TRUSTED_RECOVERY'],
  MANUAL_RECONCILIATION_REQUIRED:['effect_unknown','unknown',false,'REQUEST_MANUAL_RECONCILIATION'],
  EXPORT_LOCK_LOST:['effect_unknown','unknown',false,'REQUEST_TRUSTED_RECOVERY'],
  EXPORT_STATE_CHANGED:['effect_unknown','unknown',false,'GET_EXPORT_RUN_OR_REQUEST_RECOVERY'],
  JOURNAL_NOT_VERIFIED:['action_required','none',false,'VERIFY_IMPORT'],
  SOURCE_VERSION_CONFLICT:['conflict','none',false,'REVIEW_SOURCE_REVISION'],
  SOURCE_ACCESS_CONFLICT:['conflict','none',false,'REVIEW_SOURCE_ACCESS'],
  SOURCE_KIND_MISMATCH:['action_required','none',false,'LIST_SOURCES'],
  TARGET_FORBIDDEN:['action_required','none',false,'SELECT_APPROVED_COPY'],
  REPORT_CAPACITY_INSUFFICIENT:['action_required','none',false,'REQUEST_LARGER_COPY_TEMPLATE'],
  STALE_SELECTION:['stale','none',false,'SCAN_AND_SELECT_AGAIN'],
  SCAN_INCOMPLETE:['action_required','none',false,'REVIEW_SCAN_ISSUES']
};
export function feedbackFor(code,tool){
  const uncertain=tool==='commit_import'||tool==='apply_export'||tool==='verify_import';
  const [status,businessEffect,retryable,nextAction]=rules[code]??['failed',uncertain?'unknown':'none',false,uncertain?'CHECK_OPERATION_STATE':'REVIEW_INPUT_OR_HOST_CONFIGURATION'];
  return {code,status,businessEffect,retryable,nextAction};
}
export function operationFeedback(result){
  if(!result||!['effect_unknown','blocked','stale'].includes(result.status)||typeof result.code!=='string')return result;
  const advice=feedbackFor(result.code,'apply_export');
  return {...result,feedback:{...advice,status:result.status,businessEffect:result.status==='effect_unknown'?'unknown':result.status==='stale'?'none':advice.businessEffect}};
}
