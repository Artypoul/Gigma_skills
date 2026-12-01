import { readFileSync } from 'node:fs';
import { feedbackFor, operationFeedback } from './feedback.mjs';
import { serveBoundedRequests } from './transport.mjs';
const version=JSON.parse(readFileSync(new URL('../package.json',import.meta.url),'utf8')).version;
import { isAbsolute, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createSyntheticHost, readHostConfig } from './host.mjs';

const str={type:'string',minLength:1,maxLength:512};
const hash={type:'string',pattern:'^[a-f0-9]{64}$'};
const retry={type:'string',pattern:'^[A-Za-z0-9_-]{1,128}$'};
const integer=(min,max)=>({type:'integer',minimum:min,maximum:max});
const object=(properties,required)=>({type:'object',properties,required,additionalProperties:false});
const sourceSchema=object({sourceVersionId:str},['sourceVersionId']);
const pageSchema=object({versionId:str,offset:integer(0,100000),limit:integer(1,100)},['versionId']);
function importSummary(r){
  if(r.entries){const {entries,...summary}=r;return summary;}
  if(r.report){const {report,issues,...summary}=r;return {...summary,totals:report.totals,comparison:report.comparison,issueCount:issues.length};}
  return r;
}
export function toolsFor(store,exports,folders){
  const tool=(name,description,inputSchema,run,readOnlyHint,destructiveHint=false)=>({name,description,inputSchema,outputSchema:{type:'object',additionalProperties:true},annotations:{readOnlyHint,destructiveHint,openWorldHint:false},run});
  const list=[
    tool('prepare_roster_import','Stage a pre-registered synthetic roster; no approved roster is changed.',sourceSchema,a=>store.prepare(a.sourceVersionId,'roster'),false),
    tool('prepare_attendance_import','Stage a pre-registered synthetic monthly attendance snapshot.',sourceSchema,a=>store.prepare(a.sourceVersionId,'month'),false),
    tool('resolve_issues','Stage a pre-registered corrected source with trusted identity/evidence decisions. Never guesses or writes a correction.',sourceSchema,a=>store.prepare(a.sourceVersionId),false),
    tool('prepare_meal_evidence','Stage a trusted replacement monthly source with meal evidence, control or corrections. Evidence must be registered by the host.',sourceSchema,a=>store.prepare(a.sourceVersionId,'month'),false),
    tool('commit_import','Commit an exact staged import using approval issued by the separate trusted approver. Retry only with identical inputs.',object({importId:str,planHash:hash,approvalId:str,idempotencyKey:retry},['importId','planHash','approvalId','idempotencyKey']),a=>importSummary(store.commit(a)),false),
    tool('verify_import','Resume readback verification of an already committed import owned by this operator; never writes another version.',object({importId:str},['importId']),a=>importSummary(store.verifyImport(a.importId)),false),
    tool('list_sources','Discover host-registered synthetic snapshots accessible to this session; no names or raw payloads.',object({kind:{type:'string',enum:['roster','month']},offset:integer(0,100000),limit:integer(1,100)},[]),a=>store.listSources(a.kind,a.offset,a.limit),true),
    tool('list_rosters','Find accessible approved/partial registry versions and their scope, without names.',object({offset:integer(0,100000),limit:integer(1,100)},[]),a=>store.listRosters(a.offset,a.limit),true),
    tool('list_journals','Find accessible journal revisions for a selected registry, without names.',object({rosterId:str,offset:integer(0,100000),limit:integer(1,100)},['rosterId']),a=>store.listJournals(a.rosterId,a.offset,a.limit),true),
    tool('get_roster','Read a paginated synthetic registry. Names are omitted.',pageSchema,a=>store.rosterPage(a.versionId,a.offset,a.limit),true),
    tool('get_month_journal','Read verified monthly totals and a paginated grid; no names.',pageSchema,a=>store.journalPage(a.versionId,a.offset,a.limit),true),
    tool('get_class_summary','Read verified counts grouped by actual class on each date; unassigned rows remain in a separate null-class group.',pageSchema,a=>store.classSummary(a.versionId,a.offset,a.limit),true),
    tool('get_run','Get the state of a scoped import.',object({importId:str},['importId']),a=>store.runStatus(a.importId),true),
    tool('get_service_health','Read scoped local service health and configured capabilities; no paths or credentials.',object({},[]),()=>({...store.health(),foldersConfigured:!!folders,exportsConfigured:!!exports}),true),
    tool('get_import_issues','Read a paginated, redacted preview of staged issues; no names or raw source values.',object({importId:str,offset:integer(0,1000000),limit:integer(1,100)},['importId']),a=>store.importIssues(a.importId,a.offset,a.limit),true)
  ];
  if(folders){
    const pagination={offset:integer(0,100000),limit:integer(1,100)};
    list.push(tool('list_local_folders','List authorized local source roots; no paths.',object(pagination,[]),a=>folders.list(a.offset,a.limit),true));
    list.push(tool('scan_local_folder','Inventory one authorized source root. Stores a technical draft and source-role bindings; does not write documents.',object({rootId:str},['rootId']),a=>folders.scan(a.rootId),false));
    list.push(tool('get_folder_scan','Page redacted scan profiles and unsupported files.',object({scanId:str,...pagination},['scanId']),a=>folders.scanPage(a.scanId,a.offset,a.limit),true));
    list.push(tool('select_roster_file','Find possible roster files; never approves a roster.',object({scanId:str,...pagination},['scanId']),a=>folders.rosterCandidates(a.scanId,a.offset,a.limit),true));
    list.push(tool('select_attendance_files','Stage a class/date coverage proposal for an approved registry and exact period.',object({scanId:str,rosterId:str,start:str,end:str},['scanId','rosterId','start','end']),a=>folders.select(a.scanId,a.rosterId,a.start,a.end),false));
    list.push(tool('get_file_selection','Page candidates and unresolved files; trusted admin confirms selection.',object({selectionId:str,...pagination},['selectionId']),a=>folders.selectionPage(a.selectionId,a.offset,a.limit),true));
    list.push(tool('get_selection_coverage','Page class/date coverage, missing and conflicting candidates. Not pupil-level evidence.',object({selectionId:str,...pagination},['selectionId']),a=>folders.coveragePage(a.selectionId,a.offset,a.limit),true));
  }
  if(exports){
    list.push(tool('prepare_export','Prepare an approved-copy export from a verified journal.',object({journalId:str,targetId:str},['journalId','targetId']),a=>exports.prepare(a.journalId,a.targetId),false));
    list.push(tool('apply_export','Apply exact approved export; unknown effects remain locked.',object({planId:str,planHash:hash,approvalId:str,idempotencyKey:retry},['planId','planHash','approvalId','idempotencyKey']),a=>exports.apply(a),false,true));
    list.push(tool('get_export_run','Read scoped export operation state.',object({operationId:str},['operationId']),a=>exports.status(a.operationId),true));
  }
  return list;
}
function validate(schema,args){
  if(!args||typeof args!=='object'||Array.isArray(args))return false;
  if(schema.required.some(k=>!Object.hasOwn(args,k)))return false;
  return Object.entries(args).every(([k,v])=>{
    if(!Object.hasOwn(schema.properties,k))return false;
    const s=schema.properties[k];
    if(s.type==='string')return typeof v==='string'&&v.trim().length>0&&v.length<=(s.maxLength??512)&&(!s.pattern||new RegExp(s.pattern).test(v))&&(!s.enum||s.enum.includes(v));
    return Number.isSafeInteger(v)&&v>=s.minimum&&v<=s.maximum;
  });
}
const allowed=new Set(['ACCESS_DENIED','SOURCE_KIND_MISMATCH','INVALID_PAGE','INCOMPLETE_SOURCE_INVENTORY','INVALID_SCOPE','SOURCE_OUTSIDE_ACADEMIC_YEAR','EMPTY_ROSTER','INVALID_CALENDAR','INVALID_OBSERVATIONS','INVALID_EVIDENCE','INVALID_CONTROL','INVALID_FORECAST','INVALID_PERIOD','PERIOD_TOO_LONG','PERIOD_OUTSIDE_ROSTER','GRID_TOO_LARGE','MISSING_ATTENDANCE_RULE','INVALID_MONTH_SOURCE','PLAN_HASH_MISMATCH','APPROVAL_REQUIRED','STALE_PLAN','IDEMPOTENCY_CONFLICT','INVALID_COMMIT','COMMIT_READBACK_UNVERIFIED_RETRY_SAME_KEY','UNKNOWN_ROW_KIND','INVALID_IDENTITY_MAPPING','IDENTITY_DECISION_CONFLICT','TARGET_FORBIDDEN','TARGET_LOCKED','PROVIDER_NOT_CONFIGURED','JOURNAL_NOT_VERIFIED','STALE_TARGET','STALE_JOURNAL','INVALID_EXPORT_COMMIT','UNREPRESENTABLE_JOURNAL_DAY','MISSING_STUDENT_TOTAL_MAPPING','REPORT_MAPPING_REQUIRED','INVALID_MEMBERSHIP_DECISION','EXPORT_ROW_IDENTITY_MISMATCH','EXPORT_ROW_ANCHOR_REQUIRED','EXPORT_STABLE_ID_ANCHOR_REQUIRED','EXPORT_DATE_ANCHOR_REQUIRED','EXPORT_DATE_ANCHOR_MISMATCH','EXPORT_ANCHOR_MISMATCH','EXPORT_EXISTING_DAILY_CONFLICT','EXPORT_EXISTING_TOTAL_UNVERIFIED','EXPORT_PLAN_UPGRADE_REQUIRED','IMPORT_NOT_COMMITTED','SOURCE_ACCESS_CONFLICT','INVALID_EVIDENCE_BASE','STALE_EVIDENCE_BASE','INVALID_EVIDENCE_REVISION','READBACK_MISMATCH','REPORT_CAPACITY_INSUFFICIENT','EXPORT_TOO_LARGE','EXPORT_UNVERIFIED_CELL','XLSX_BINDING_REQUIRED','SOURCE_VERSION_CONFLICT','SOURCE_TOO_LARGE','EXPORT_PLAN_TOO_LARGE','MEMBERSHIP_REVIEW_REQUIRED','INVALID_BATCH_FILES','SOURCE_PATH_CHANGED','XLSX_READ_FAILED','INVALID_DATE_MAPPING','DATE_HEADER_MISMATCH','UNCLASSIFIED_PHYSICAL_ROW','SEPARATE_APPROVER_REQUIRED','EXPORT_LOCK_LOST','EXPORT_STATE_CHANGED','EXPORT_PLAN_CHANGED','TARGET_ID_MISMATCH','SCAN_INCOMPLETE','STALE_SELECTION','SELECTION_CONFLICT','SELECTION_INCOMPLETE','TRUSTED_EXCLUSION_REQUIRED','TRUSTED_REVIEW_REQUIRED','SCAN_MANIFEST_TOO_LARGE','SELECTION_TOO_LARGE','MISSING_ID_NAMESPACE','MISSING_SOURCE_LEGEND','XLSX_BINDING_CONFLICT','FOLDER_PATH_CHANGED','FOLDER_ALIAS_FORBIDDEN','INVALID_SOURCE_LEGEND','ROSTER_PROFILE_REQUIRED','STALE_SOURCE']);
const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const response=(result,structured)=>{const body=operationFeedback(result);return {content:[{type:'text',text:JSON.stringify(body)}],...(structured?{structuredContent:body}:{}),isError:false};};
const error=(code,name,structured)=>{const body=feedbackFor(code,name);return {content:[{type:'text',text:JSON.stringify(body)}],...(structured?{structuredContent:body}:{}),isError:true};};
export function createDispatcher(store,{exports,folders}={}){
  let phase='new',structured=false;
  const tools=toolsFor(store,exports,folders),byName=new Map(tools.map(t=>[t.name,t]));
  const envelope=(id,value,isError=false)=>({jsonrpc:'2.0',id,[isError?'error':'result']:value});
  const rpcError=(id,code,message)=>envelope(id,{code,message},true);
  return msg=>{
    if(!msg||typeof msg!=='object'||Array.isArray(msg)||msg.jsonrpc!=='2.0'||typeof msg.method!=='string')return rpcError(null,-32600,'Invalid Request');
    const notification=!Object.hasOwn(msg,'id'),id=msg.id;
    if(!notification&&!(typeof id==='string'||Number.isSafeInteger(id)||id===null))return rpcError(null,-32600,'Invalid Request');
    if(notification){
      if(msg.method==='notifications/initialized'&&phase==='initializing')phase='ready';
      return null;
    }
    if(msg.method==='initialize'){
      if(phase!=='new')return rpcError(id,-32600,'Already initialized');
      if(!record(msg.params)||typeof msg.params.protocolVersion!=='string'||!record(msg.params.capabilities)||!record(msg.params.clientInfo)||typeof msg.params.clientInfo.name!=='string'||!msg.params.clientInfo.name.trim()||typeof msg.params.clientInfo.version!=='string'||!msg.params.clientInfo.version.trim())return rpcError(id,-32602,'Invalid params');
      const supported=['2025-11-25','2025-06-18','2025-03-26','2024-11-05'];
      phase='initializing';const protocolVersion=supported.includes(msg.params.protocolVersion)?msg.params.protocolVersion:supported[0];
      structured=['2025-11-25','2025-06-18'].includes(protocolVersion);
      return envelope(id,{protocolVersion,capabilities:{tools:{listChanged:false}},serverInfo:{name:'school-meals-synthetic',version},instructions:'Synthetic data only. Host registers sources and supplies approvals. Only pre-registered synthetic inputs and, if enabled, separately approved synthetic copies.'});
    }
    if(msg.method==='ping')return envelope(id,{});
    if(phase!=='ready')return rpcError(id,-32000,'Not initialized');
    if(msg.method==='tools/list')return envelope(id,{tools:tools.map(({run,outputSchema,...descriptor})=>structured?{...descriptor,outputSchema}:descriptor)});
    if(msg.method!=='tools/call')return rpcError(id,-32601,'Method not found');
    const t=byName.get(msg.params?.name),args=msg.params?.arguments===undefined?{}:msg.params.arguments;
    if(!t||!validate(t.inputSchema,args))return rpcError(id,-32602,'Invalid tool or arguments');
    const failed=e=>envelope(id,error(allowed.has(e?.message)?e.message:'OPERATION_FAILED',t.name,structured));
    try{const result=t.run(args);return result&&typeof result.then==='function'?result.then(v=>envelope(id,response(v,structured)),failed):envelope(id,response(result,structured));}
    catch(e){return failed(e);}
  };
}
async function main(){
  const {SCHOOL_MEALS_SYNTHETIC,SCHOOL_MEALS_DB,SCHOOL_MEALS_SCHOOL,SCHOOL_MEALS_ACTOR,SCHOOL_MEALS_HOST_CONFIG}=process.env;
  let db,dispatch;
  if(SCHOOL_MEALS_HOST_CONFIG){
    const host=createSyntheticHost(readHostConfig(SCHOOL_MEALS_HOST_CONFIG));db=host.db;
    dispatch=createDispatcher(host.store,{exports:host.exports,folders:host.folders});
  }else{
    if(SCHOOL_MEALS_SYNTHETIC!=='1'||!SCHOOL_MEALS_DB||!isAbsolute(SCHOOL_MEALS_DB)||!SCHOOL_MEALS_SCHOOL||!SCHOOL_MEALS_ACTOR)throw Error('Explicit synthetic host configuration required');
    const host=createSyntheticHost({syntheticOnly:true,database:SCHOOL_MEALS_DB,school:SCHOOL_MEALS_SCHOOL,actor:SCHOOL_MEALS_ACTOR});
    db=host.db;dispatch=createDispatcher(host.store);
  }
  // Bounded framing before parse; never log source payloads or stack traces.
  try{
    await serveBoundedRequests(process.stdin,dispatch,async result=>{
      let encoded=JSON.stringify(result)+'\n';
      if(Buffer.byteLength(encoded)>2*1024*1024)encoded=JSON.stringify({jsonrpc:'2.0',id:result.id,error:{code:-32000,message:'Response too large; request a smaller page'}})+'\n';
      if(!process.stdout.write(encoded))await new Promise(resolve=>process.stdout.once('drain',resolve));
    });
  }finally{db.close();}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  main().catch(()=>{process.stderr.write('School Meals startup or transport failed\n');process.exitCode=1;});
}
