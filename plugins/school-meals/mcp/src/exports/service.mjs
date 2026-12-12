import { createHash, randomUUID } from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';
import { SchoolMealsStore } from '../store.mjs';
import { transaction } from '../db/sqlite.mjs';
import { matchesDateHeader } from '../integrations/workbook.mjs';
const check=(x,code)=>{if(!x)throw Error(code);};
const string=x=>typeof x==='string'&&x.trim().length>0&&x.length<=512;
const scalar=x=>x===null||typeof x==='number'&&Number.isFinite(x)||typeof x==='string'&&x.length<=32767;
const json=JSON.stringify,parse=JSON.parse;
const stable=x=>Array.isArray(x)?x.map(stable):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,stable(x[k])])):x;
const hash=x=>createHash('sha256').update(json(stable(x))).digest('hex');
const coord=(s,r,c)=>json([s,r,c]);
const normalized=x=>string(x)?x.trim().normalize('NFC').toLowerCase().replace(/ё/g,'е').replace(/\s+/g,' '):null;
const empty=x=>x===null||x==='';
const rowLocation=(s,r)=>json([s,r]);
const dayKey=(r,d)=>json([r,d]);
function reportChunks(value){
  const chunks=[];let start=0;
  while(start<value.length){
    let end=Math.min(start+30000,value.length);
    // Never cut a Unicode surrogate pair between two physical cells.
    if(end<value.length&&/[\uD800-\uDBFF]/.test(value[end-1]))end--;
    chunks.push(value.slice(start,end));start=end;
  }
  return chunks;
}
function cells(w){
  check(w&&string(w.fileId)&&string(w.version)&&Array.isArray(w.sheets)&&w.sheets.length>0,'INVALID_TARGET_SNAPSHOT');
  const map=new Map();let total=0;
  for(const s of w.sheets){
    check(string(s.id)&&Number.isSafeInteger(s.rowCount)&&s.rowCount>0&&Number.isSafeInteger(s.columnCount)&&s.columnCount>0&&s.columnCount<=256&&s.rows.length===s.rowCount,'INVALID_TARGET_SNAPSHOT');
    total+=s.rowCount*s.columnCount;check(total<=100000,'TARGET_TOO_LARGE');
    for(let i=0;i<s.rows.length;i++){
      const r=s.rows[i];check(r.index===i+1&&r.cells.length===s.columnCount,'INVALID_TARGET_SNAPSHOT');
      for(let j=0;j<r.cells.length;j++){
        const c=r.cells[j],k=coord(s.id,i+1,j+1);
        check(c.column===j+1&&!map.has(k)&&Object.hasOwn(c,'value')&&(c.formula===null||typeof c.formula==='string'),'INVALID_TARGET_SNAPSHOT');map.set(k,c);
      }
    }
  }return map;
}
function structure(w){
  // Exclude the provider's observation version but retain all workbook, sheet,
  // row, and column metadata, merge/protection definitions and part inventory.
  const {version,sheets,...rest}=w;
  return {...rest,sheets:sheets.map(s=>{const {rows,...other}=s;return {...other,rows:rows.map(r=>{const {cells,...meta}=r;
    if(w.provider==='xlsx'&&meta.metadata){const {r:physicalRow,...attributes}=meta.metadata;meta.metadata=attributes;}
    return meta;})};})};
}
function cellStructure(c){
  const {value,type,raw,rawType,...rest}=c;
  if(rest.formulaAttributes===null)delete rest.formulaAttributes;
  if(raw&&typeof raw==='object'){
    const {userEnteredValue,effectiveValue,formattedValue,...preserved}=raw;
    if(Object.keys(preserved).length)rest.raw=preserved;
  }
  return rest;
}
// Only trusted administration registers copy targets and forbids source IDs.
// In particular an ID is not a permission just because the model knows it.
export function forbidExportTarget(db,{school,provider,fileId}){
  check(string(school)&&string(provider)&&string(fileId),'INVALID_TARGET_REGISTRATION');
  transaction(db,()=>db.prepare('INSERT OR IGNORE INTO forbidden_targets VALUES(?,?,?)').run(school,provider,fileId));
}
export function registerSyntheticCopy(db,{school,provider,fileId,template,actors,copyOnly}){
  check(copyOnly===true&&string(school)&&['google-sheets','xlsx','synthetic'].includes(provider)&&string(fileId)&&Array.isArray(template)&&template.length>0&&template.length<=100000&&Array.isArray(actors)&&actors.every(string),'INVALID_TARGET_REGISTRATION');
  const id=randomUUID();
  return transaction(db,()=>{
    check(!db.prepare('SELECT 1 FROM forbidden_targets WHERE provider=? AND file_id=?').get(provider,fileId),'TARGET_FORBIDDEN');
    check(!db.prepare('SELECT 1 FROM export_targets WHERE provider=? AND file_id=?').get(provider,fileId),'TARGET_ALREADY_REGISTERED');
    check(!db.prepare("SELECT 1 FROM sources WHERE source_key=? OR json_extract(payload,'$.workbook.fileId')=? OR EXISTS(SELECT 1 FROM json_each(sources.payload,'$.workbooks') w WHERE json_extract(w.value,'$.fileId')=?)").get(fileId,fileId,fileId),'TARGET_FORBIDDEN');
    if(provider==='xlsx')check(db.prepare("SELECT 1 FROM xlsx_file_bindings WHERE file_id=? AND kind='copy'").get(fileId),'XLSX_BINDING_REQUIRED');
    db.prepare('INSERT INTO export_targets VALUES(?,?,?,?,?)').run(school,id,provider,fileId,json(template));
    for(const a of new Set(actors)){
      check(db.prepare('SELECT 1 FROM roles WHERE school_id=? AND actor_id=?').get(school,a),'ACCESS_DENIED');
      db.prepare('INSERT INTO export_access VALUES(?,?,?)').run(school,id,a);
    }return id;
  });
}
export class ExportService {
  #db;#school;#actor;#store;#providers;
  constructor(db,principal,providers){
    this.#db=db;this.#school=principal.school;this.#actor=principal.actor;this.#store=new SchoolMealsStore(db,principal);this.#providers=providers;
  }
  #one(sql,...args){return this.#db.prepare(sql).get(this.#school,...args);}
  #all(sql,...args){return this.#db.prepare(sql).all(this.#school,...args);}
  #run(sql,...args){return this.#db.prepare(sql).run(this.#school,...args);}
  #role(roles,actor=this.#actor){check(this.#all('SELECT role FROM roles WHERE school_id=? AND actor_id=?',actor).some(r=>roles.includes(r.role)),'ACCESS_DENIED');}
  #target(id,actor=this.#actor){
    const t=this.#one('SELECT t.* FROM export_targets t JOIN export_access a ON a.school_id=t.school_id AND a.target_id=t.id WHERE t.school_id=? AND t.id=? AND a.actor_id=?',id,actor);
    check(t,'ACCESS_DENIED');
    check(!this.#db.prepare('SELECT 1 FROM forbidden_targets WHERE provider=? AND file_id=?').get(t.provider,t.file_id),'TARGET_FORBIDDEN');
    // A captured donor/roster workbook can never become an export target.
    check(!this.#db.prepare("SELECT 1 FROM sources WHERE source_key=? OR json_extract(payload,'$.workbook.fileId')=? OR EXISTS(SELECT 1 FROM json_each(sources.payload,'$.workbooks') w WHERE json_extract(w.value,'$.fileId')=?)").get(t.file_id,t.file_id,t.file_id),'TARGET_FORBIDDEN');
    return t;
  }
  #provider(t){
    const p=this.#providers.get(t.provider);check(p&&typeof p.read==='function'&&typeof p.writeCells==='function','PROVIDER_NOT_CONFIGURED');
    if(t.provider==='xlsx'){
      const binding=this.#db.prepare("SELECT path_hash FROM xlsx_file_bindings WHERE file_id=? AND kind='copy'").get(t.file_id);
      check(binding&&typeof p.pathIdentity==='function'&&p.pathIdentity(t.file_id)===binding.path_hash,'XLSX_BINDING_REQUIRED');
    }
    return p;
  }
  #journal(id,actor=this.#actor){
    const store=actor===this.#actor?this.#store:new SchoolMealsStore(this.#db,{school:this.#school,actor});
    const result=store.readJournal(id);
    check(result.report,'JOURNAL_NOT_VERIFIED');
    const period=this.#one('SELECT p.roster_id,(SELECT max(latest.revision) FROM journals latest WHERE latest.school_id=j.school_id AND latest.period_id=j.period_id) AS head FROM journals j JOIN periods p ON p.school_id=j.school_id AND p.id=j.period_id WHERE j.school_id=? AND j.id=?',id);
    check(period,'JOURNAL_NOT_VERIFIED');
    const roster=store.readRoster(period.roster_id);
    return {result,roster,head:period.head,grid:this.#all('SELECT * FROM journal_cells WHERE school_id=? AND journal_id=?',id)};
  }
  #freshJournal(payload,journal){
    check(payload.contract===3,'EXPORT_PLAN_UPGRADE_REQUIRED');
    check(Number.isSafeInteger(payload.journalHead)&&payload.journalHead===journal.head,'STALE_JOURNAL');
  }
  #plan(id){
    const p=this.#one('SELECT * FROM export_plans WHERE school_id=? AND id=?',id);check(p,'ACCESS_DENIED');return p;
  }
  #build(before,template,journal){
    const source=cells(before),seen=new Set(),mappedDays=new Set(),metrics=new Set(),effects=[],report=journal.result.report;
    const grid=new Map(journal.grid.map(c=>[dayKey(c.row_key,c.day),c]));
    const students=new Map(report.byStudent.map(s=>[s.key,s])),dates=new Map(report.byDate.map(d=>[d.date,d]));
    const roster=new Map(journal.roster.entries.map(e=>[e.rowKey,e]));
    const rowAnchors=new Map(),usedRows=new Map(),dateAnchors=new Map(),headersByColumn=new Map(),monthCells=new Set();
    const sheetById=new Map(before.sheets.map(s=>[s.id,s]));
    // First bind immutable semantic anchors to the actual recipient and date.
    // The map's coordinates alone are not evidence of correct row identity.
    for(const m of template){
      if(!['student-name','student-class','student-id','date-header'].includes(m?.kind))continue;
      check(string(m.sheetId)&&Number.isSafeInteger(m.row)&&m.row>0&&Number.isSafeInteger(m.column)&&m.column>0,'INVALID_TEMPLATE');
      const c=source.get(coord(m.sheetId,m.row,m.column));
      check(c&&c.formula===null&&!c.formulaRange&&!c.mergedRange&&c.type!=='error','EXPORT_ANCHOR_MISMATCH');
      if(m.kind==='date-header'){
        check(dates.has(m.date),'EXPORT_DATE_ANCHOR_MISMATCH');
        const sheet=sheetById.get(m.sheetId),h=c.value;
        const options={serial:m.serial===true,date1904:sheet.date1904===true};
        let matched=matchesDateHeader(h,m.date,options);
        if(m.monthCell){
          const {row,column}=m.monthCell,k=coord(m.sheetId,row,column),mc=source.get(k);
          check(Number.isSafeInteger(row)&&Number.isSafeInteger(column)&&mc&&mc.formula===null&&!mc.formulaRange&&!mc.mergedRange&&mc.type!=='error'&&mc.value===m.date.slice(0,7),'EXPORT_DATE_ANCHOR_MISMATCH');
          monthCells.add(k);
          matched ||= matchesDateHeader(h,m.date,{...options,monthAnchor:mc.value});
        }
        const k=coord(m.sheetId,m.row,m.column);
        check(matched&&!dateAnchors.has(k),'EXPORT_DATE_ANCHOR_MISMATCH');
        dateAnchors.set(k,m.date);
        const column=coord(m.sheetId,0,m.column),headers=headersByColumn.get(column)??[];
        headers.push(m.row);headersByColumn.set(column,headers);
      }else{
        const entry=roster.get(m.rowKey);
        check(entry?.studentId,'EXPORT_ROW_IDENTITY_MISMATCH');
        const location=rowLocation(m.sheetId,m.row),old=rowAnchors.get(m.rowKey)??{location,kinds:new Set()};
        check(old.location===location&&!old.kinds.has(m.kind)&&(!usedRows.has(location)||usedRows.get(location)===m.rowKey),'EXPORT_ROW_IDENTITY_MISMATCH');
        if(m.kind==='student-id'){
          check(string(m.namespace)&&!empty(c.value)&&this.#one('SELECT 1 FROM external_ids WHERE school_id=? AND student_id=? AND namespace=? AND external_id=?',entry.studentId,m.namespace,String(c.value)),'EXPORT_ROW_IDENTITY_MISMATCH');
        }else{
          const expected=normalized(m.kind==='student-name'?entry.name:entry.class);
          check(expected!==null&&normalized(c.value)===expected,'EXPORT_ROW_IDENTITY_MISMATCH');
        }
        old.kinds.add(m.kind);rowAnchors.set(m.rowKey,old);usedRows.set(location,m.rowKey);
      }
    }
    for(const headers of headersByColumn.values())headers.sort((a,b)=>a-b);
    const identityCounts=new Map();
    for(const e of roster.values()){const k=json([normalized(e.name),normalized(e.class)]);identityCounts.set(k,(identityCounts.get(k)??0)+1);}
    const requireRow=m=>{
      const a=rowAnchors.get(m.rowKey),e=roster.get(m.rowKey);
      check(a&&a.location===rowLocation(m.sheetId,m.row)&&a.kinds.has('student-name')&&a.kinds.has('student-class'),'EXPORT_ROW_ANCHOR_REQUIRED');
      check(identityCounts.get(json([normalized(e.name),normalized(e.class)]))===1||a.kinds.has('student-id'),'EXPORT_STABLE_ID_ANCHOR_REQUIRED');
    };
    const requireDate=m=>{
      check(Number.isSafeInteger(m.headerRow)&&m.headerRow>0&&m.headerRow<m.row&&dateAnchors.get(coord(m.sheetId,m.headerRow,m.column))===m.date,'EXPORT_DATE_ANCHOR_REQUIRED');
      // When a later repeated header for this column is present, never
      // bind a cell in that block to an earlier block's date.
      const headers=headersByColumn.get(coord(m.sheetId,0,m.column))??[];
      let lo=0,hi=headers.length;
      while(lo<hi){const mid=(lo+hi)>>1;if(headers[mid]<m.row)lo=mid+1;else hi=mid;}
      check(headers[lo-1]===m.headerRow,'EXPORT_DATE_ANCHOR_MISMATCH');
    };
    const count=(row,metric)=>{
      check(row&&['absences','visits','meals','marksInGrid','attendanceUnknown','attendanceConflicts','mealUnknown','mealConflicts','directMeals','attendanceBasedMeals'].includes(metric)&&Object.hasOwn(row,metric),'INVALID_METRIC_MAPPING');
      if(metric==='absences'&&(row.attendanceUnknown||row.attendanceConflicts))return null;
      if(metric==='visits'&&(row.attendanceUnknown||row.attendanceConflicts))return null;
      if(metric==='meals'&&(row.mealUnknown||row.mealConflicts))return null;
      return row[metric];
    };
    const reportSlots=template.filter(m=>m?.kind==='report'),chunks=reportChunks(json(report));
    const legacy=reportSlots.length===1&&reportSlots[0].part===undefined;
    check(reportSlots.length>0&&(legacy||reportSlots.every(m=>Number.isSafeInteger(m.part)&&m.part>=1&&m.part<=reportSlots.length)&&new Set(reportSlots.map(m=>m.part)).size===reportSlots.length),'REPORT_MAPPING_REQUIRED');
    check(chunks.length<=reportSlots.length,'REPORT_CAPACITY_INSUFFICIENT');
    for(const m of template){
      check(m&&string(m.sheetId)&&Number.isSafeInteger(m.row)&&m.row>0&&Number.isSafeInteger(m.column)&&m.column>0,'INVALID_TEMPLATE');
      const k=coord(m.sheetId,m.row,m.column),c=source.get(k);
      check(c&&!seen.has(k),'INVALID_OR_DUPLICATE_TARGET_CELL');seen.add(k);
      // Error/cacheless cells and members of formula or merged ranges cannot
      // act as independent mapped cells, even without a local formula element.
      check(!c.formulaRange&&!c.mergedRange&&c.type!=='error'&&(c.formula===null||c.value!==null),'EXPORT_UNVERIFIED_CELL');
      let value;
      if(['student-name','student-class','student-id','date-header'].includes(m.kind)){
        value=c.value; // immutable anchors are verified but never written
      }else if(m.kind==='daily'){
        requireRow(m);requireDate(m);
        const d=dayKey(m.rowKey,m.date),g=grid.get(d);check(g&&!mappedDays.has(d),'INVALID_DAILY_MAPPING');mappedDays.add(d);
        // Unknown, conflicting, or excluded cells are not overwritten.
        value=['A','P'].includes(g.attendance)?parse(g.value):c.value;
        if(['A','P'].includes(g.attendance)&&g.reason!=='confirmed correction'&&!empty(c.value)&&!Object.is(c.value,value)){
          check(g.attendance==='A'&&typeof c.value==='string'&&c.value.trim()==='1','EXPORT_EXISTING_DAILY_CONFLICT');
        }
      }else if(m.kind==='student'){
        requireRow(m);
        const s=students.get(m.rowKey),k=json([m.rowKey,m.metric]);check(!metrics.has(k),'DUPLICATE_METRIC_MAPPING');metrics.add(k);value=count(s,m.metric);
      }else if(m.kind==='date'){
        requireDate(m);value=count(dates.get(m.date),m.metric);
      }else if(m.kind==='total'){
        value=count(report.totals,m.metric);
      }else if(m.kind==='report'){
        value=chunks[(legacy?1:m.part)-1]??null;
      }else throw Error('INVALID_TEMPLATE_FIELD');
      if(['student','date','total'].includes(m.kind)&&value===null)check(empty(c.value),'EXPORT_EXISTING_TOTAL_UNVERIFIED');
      check(scalar(value),'UNSUPPORTED_EXPORT_VALUE');
      // The OOXML writer does not recalculate formulas. If the cached value
      // already differs from the intended output, block before any mutation.
      if(before.provider==='xlsx'&&c.formula!==null)check(Object.is(c.value,value),'EXPORT_UNVERIFIED_CELL');
      // A template formula may be checked, never replaced.
      effects.push({sheetId:m.sheetId,row:m.row,column:m.column,value,formula:c.formula,write:c.formula===null&&!Object.is(c.value,value)});
    }
    check(!effects.some(e=>e.write&&monthCells.has(coord(e.sheetId,e.row,e.column))),'EXPORT_DATE_ANCHOR_MISMATCH');
    check(effects.filter(e=>e.write).length<=10000,'EXPORT_TOO_LARGE');
    for(const g of journal.grid)if(g.eligible!==0)check(mappedDays.has(dayKey(g.row_key,g.day)),'UNREPRESENTABLE_JOURNAL_DAY');
    for(const s of report.byStudent)for(const metric of ['absences','visits'])check(metrics.has(json([s.key,metric])),'MISSING_STUDENT_TOTAL_MAPPING');
    return effects;
  }
  async prepare(journalId,targetId){
    this.#role(['operator']);const t=this.#target(targetId),j=this.#journal(journalId);
    const before=await this.#provider(t).read(t.file_id);check(before.fileId===t.file_id&&before.provider===t.provider,'TARGET_ID_MISMATCH');
    // A selected historical journal remains exportable, but evidence arriving
    // after preparation invalidates that plan and requires fresh approval.
    const effects=this.#build(before,parse(t.template),j),payload={contract:3,journalHead:j.head,before,effects,journalStatus:j.result.status};
    check(Buffer.byteLength(json(payload))<=16*1024*1024,'EXPORT_PLAN_TOO_LARGE');
    return transaction(this.#db,()=>{
      this.#role(['operator']);this.#target(targetId);this.#freshJournal(payload,this.#journal(journalId));
      const planId=randomUUID(),planHash=hash([targetId,journalId,payload]);
      this.#run('INSERT INTO export_plans VALUES(?,?,?,?,?,?,?)',planId,this.#actor,targetId,journalId,planHash,json(payload));
      return {planId,planHash,status:'staged',changes:effects.filter(e=>e.write).length,verifiedFields:effects.length,journalStatus:j.result.status};
    });
  }
  approve(planId,planHash){
    return transaction(this.#db,()=>{
      this.#role(['approver']);const p=this.#plan(planId);this.#target(p.target_id);const journal=this.#journal(p.journal_id);
      check(p.actor_id!==this.#actor,'SEPARATE_APPROVER_REQUIRED');check(p.hash===planHash,'PLAN_HASH_MISMATCH');
      this.#freshJournal(parse(p.payload),journal);
      const approvalId=randomUUID();this.#run('INSERT INTO export_approvals VALUES(?,?,?,?,?,?,NULL)',approvalId,planId,this.#actor,planHash,Date.now()+900000);
      return {approvalId};
    });
  }
  #approval(p,id,planHash){
    const a=this.#one('SELECT * FROM export_approvals WHERE school_id=? AND id=? AND plan_id=?',id,p.id);
    check(a&&a.hash===planHash&&a.consumed===null&&a.expires>Date.now()&&a.actor_id!==this.#actor,'APPROVAL_REQUIRED');
    this.#role(['approver'],a.actor_id);this.#target(p.target_id,a.actor_id);this.#journal(p.journal_id,a.actor_id);return a;
  }
  #lock(op){check(this.#one('SELECT operation_id FROM export_locks WHERE school_id=? AND target_id=?',op.target_id)?.operation_id===op.id,'EXPORT_LOCK_LOST');}
  #result(op){return {operationId:op.id,status:op.state,...(op.result?parse(op.result):{})};}
  #finish(op,state,result){
    this.#db.prepare('UPDATE export_operations SET state=?,result=? WHERE school_id=? AND id=?').run(state,json(result),this.#school,op.id);
    this.#run('DELETE FROM export_locks WHERE school_id=? AND target_id=? AND operation_id=?',op.target_id,op.id);
  }
  #verify(before,after,effects){
    check(after.fileId===before.fileId&&after.provider===before.provider&&isDeepStrictEqual(stable(structure(before)),stable(structure(after))),'EXPORT_STRUCTURE_MISMATCH');
    const a=cells(before),b=cells(after),map=new Map(effects.map(e=>[coord(e.sheetId,e.row,e.column),e]));
    check(a.size===b.size,'EXPORT_COVERAGE_MISMATCH');
    for(const [k,c] of a){
      const read=b.get(k),e=map.get(k);check(read,'EXPORT_COVERAGE_MISMATCH');
      if(!e){check(isDeepStrictEqual(stable(c),stable(read)),'UNAUTHORIZED_CELL_CHANGE');continue;}
      check(read.type!=='error'&&(read.formula===null||read.value!==null)&&Object.is(read.value,e.value)&&read.formula===e.formula&&isDeepStrictEqual(stable(cellStructure(c)),stable(cellStructure(read))),'EXPORT_READBACK_MISMATCH');
      if(!e.write&&c.formula===null)check(isDeepStrictEqual(stable(c),stable(read)),'EXPORT_READBACK_MISMATCH');
    }
    return {verifiedFields:effects.length,version:after.version};
  }
  async apply({planId,planHash,approvalId,idempotencyKey}){
    check(string(planId)&&string(approvalId)&&/^[a-f0-9]{64}$/.test(planHash??'')&&/^[A-Za-z0-9_-]{1,128}$/.test(idempotencyKey??''),'INVALID_EXPORT_COMMIT');
    const reserved=transaction(this.#db,()=>{
      this.#role(['operator']);const p=this.#plan(planId);check(p.actor_id===this.#actor&&p.hash===planHash,'ACCESS_DENIED');
      const target=this.#target(p.target_id);this.#journal(p.journal_id);
      const old=this.#one('SELECT * FROM export_operations WHERE school_id=? AND actor_id=? AND retry_key=?',this.#actor,idempotencyKey);
      if(old){check(old.plan_id===planId&&old.hash===planHash&&old.approval_id===approvalId,'IDEMPOTENCY_CONFLICT');return {old};}
      check(parse(p.payload).contract===3,'EXPORT_PLAN_UPGRADE_REQUIRED');
      this.#approval(p,approvalId,planHash);
      check(!this.#one('SELECT 1 FROM export_locks WHERE school_id=? AND target_id=?',p.target_id),'TARGET_LOCKED');
      const id=randomUUID();this.#run('INSERT INTO export_operations VALUES(?,?,?,?,?,?,?,?,?,NULL)',id,this.#actor,idempotencyKey,planId,approvalId,planHash,p.target_id,'preflight');
      this.#run('INSERT INTO export_locks VALUES(?,?,?)',p.target_id,id);
      return {p,target,op:this.#one('SELECT * FROM export_operations WHERE school_id=? AND id=?',id)};
    });
    if(reserved.old)return this.#result(reserved.old);
    const {p,target,op}=reserved,payload=parse(p.payload);
    let intent=false;
    try{
      const provider=this.#provider(target);
      const current=await provider.read(target.file_id);
      if(hash(current)!==hash(payload.before)){
        transaction(this.#db,()=>{this.#lock(op);this.#finish(op,'stale',{code:'STALE_TARGET'});});
        return {operationId:op.id,status:'stale',code:'STALE_TARGET'};
      }
      transaction(this.#db,()=>{
        this.#role(['operator']);this.#lock(op);this.#target(target.id);
        const journal=this.#journal(p.journal_id);this.#approval(p,approvalId,planHash);
        this.#freshJournal(payload,journal);
        check(hash(this.#build(current,parse(target.template),journal))===hash(payload.effects),'EXPORT_PLAN_CHANGED');
        check(this.#one('SELECT state FROM export_operations WHERE school_id=? AND id=?',op.id)?.state==='preflight','EXPORT_STATE_CHANGED');
        this.#db.prepare("UPDATE export_operations SET state='effect_unknown' WHERE school_id=? AND id=?").run(this.#school,op.id);
        this.#db.prepare('UPDATE export_approvals SET consumed=? WHERE school_id=? AND id=?').run(Date.now(),this.#school,approvalId);
      });
      // Intent is durable before dispatch; any lost response, restart, or
      // failed verification retains the target lock. No blind write retries.
      intent=true;
      const changes=payload.effects.filter(e=>e.write).map(({sheetId,row,column,value})=>({sheetId,row,column,value}));
      if(changes.length)await provider.writeCells(target.file_id,changes,current.version);
      const after=await provider.read(target.file_id),verified=this.#verify(payload.before,after,payload.effects);
      const result={...verified,journalStatus:payload.journalStatus};
      transaction(this.#db,()=>{this.#role(['operator']);this.#lock(op);this.#target(target.id);this.#journal(p.journal_id);this.#finish(op,'verified',result);});
      return {operationId:op.id,status:'verified',...result};
    }catch(error){
      if(!intent){
        const stale=error?.message==='STALE_JOURNAL',status=stale?'stale':'blocked',code=stale?'STALE_JOURNAL':'PREFLIGHT_FAILED';
        transaction(this.#db,()=>{this.#lock(op);this.#finish(op,status,{code});});
        return {operationId:op.id,status,code};
      }
      return {operationId:op.id,status:'effect_unknown',code:'TRUSTED_RECOVERY_REQUIRED'};
    }
  }
  status(operationId){
    this.#role(['operator','approver','reader']);
    const op=this.#one('SELECT * FROM export_operations WHERE school_id=? AND id=?',operationId);check(op,'ACCESS_DENIED');
    this.#target(op.target_id);this.#journal(this.#plan(op.plan_id).journal_id);return this.#result(op);
  }
  // Trusted recovery, not an MCP tool. Only a separate approver may attest
  // that the previous provider request is no longer in flight. Evidence is
  // recorded; mixed/unexpected state stays locked for manual investigation.
  async recover(operationId,{settled,receipt}){
    this.#role(['approver']);check(settled===true&&string(receipt),'PROVIDER_SETTLEMENT_REQUIRED');
    const op=this.#one('SELECT * FROM export_operations WHERE school_id=? AND id=?',operationId);check(op&&op.actor_id!==this.#actor,'ACCESS_DENIED');
    const p=this.#plan(op.plan_id),target=this.#target(op.target_id),payload=parse(p.payload);
    this.#journal(p.journal_id);check(['preflight','effect_unknown'].includes(op.state),'EXPORT_STATE_CHANGED');this.#lock(op);
    const observed=await this.#provider(target).read(target.file_id);
    let state,result;
    if(hash(observed)===hash(payload.before)){state='blocked';result={code:'SETTLED_WITHOUT_VERIFIED_WRITE',recoveryReceipt:receipt};}
    else{
      try{result={...this.#verify(payload.before,observed,payload.effects),journalStatus:payload.journalStatus,recoveryReceipt:receipt};state='verified';}
      catch{return {operationId,status:'effect_unknown',code:'MANUAL_RECONCILIATION_REQUIRED'};}
    }
    transaction(this.#db,()=>{
      this.#role(['approver']);this.#lock(op);this.#target(op.target_id);this.#journal(p.journal_id);
      check(this.#one('SELECT state FROM export_operations WHERE school_id=? AND id=?',op.id)?.state===op.state,'EXPORT_STATE_CHANGED');
      this.#finish(op,state,result);
    });return {operationId,status:state,...result};
  }
}
