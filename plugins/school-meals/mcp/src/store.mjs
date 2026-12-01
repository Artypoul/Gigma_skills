import { createHash, randomUUID } from 'node:crypto';
import { createRequire } from 'node:module';
import { isDeepStrictEqual } from 'node:util';
import { transaction } from './db/sqlite.mjs';
const require=createRequire(import.meta.url);
const {auditMealJournal}=require('../../skills/fill-meal-attendance/scripts/validate-journal.cjs');
const fail=code=>{throw new Error(code);};
const check=(condition,code)=>{if(!condition)fail(code);};
const str=v=>typeof v==='string'&&v.trim().length>0&&v.length<=512;
const norm=v=>str(v)?v.trim().normalize('NFC').toLowerCase().replace(/ё/g,'е').replace(/\s+/g,' '):null;
const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&!Number.isNaN(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const json=v=>JSON.stringify(v);
const parse=v=>JSON.parse(v);
const hash=v=>createHash('sha256').update(json(v)).digest('hex');
const unique=(xs,fn)=>new Set(xs.map(fn)).size===xs.length;
const index=(xs,fn)=>new Map(xs.map(x=>[fn(x),x]));
const key=(a,b)=>json([a,b]);
const dateList=(start,end)=>{
  check(day(start)&&day(end)&&start<=end,'INVALID_PERIOD');
  const list=[];
  for(let t=Date.parse(start);t<=Date.parse(end);t+=86400000){
    check(list.length<31,'PERIOD_TOO_LONG');
    list.push(new Date(t).toISOString().slice(0,10));
  }return list;
};
// Append only uncovered intervals. Existing historical evidence is immutable.
const nextDate=(value,offset)=>new Date(Date.parse(value)+offset*86400000).toISOString().slice(0,10);
function uncoveredIntervals(start,end,existing){
  const gaps=[];let cursor=start;
  for(const interval of [...existing].sort((a,b)=>a.start.localeCompare(b.start))){
    if(interval.end<cursor)continue;
    if(interval.start>end)break;
    if(interval.start>cursor)gaps.push({start:cursor,end:nextDate(interval.start,-1)});
    if(interval.end>=end)return gaps;
    cursor=nextDate(interval.end,1);
  }
  if(cursor<=end)gaps.push({start:cursor,end});
  return gaps;
}
const scalar=v=>v===null||typeof v==='string'||typeof v==='number'&&Number.isFinite(v);
const inventory=(expected,rows)=>{
  check(Array.isArray(expected)&&Array.isArray(rows)&&expected.length>0&&expected.length<=10000&&expected.every(str)&&unique(expected,x=>x)&&rows.every(r=>r&&str(r.rowKey))&&isDeepStrictEqual(expected,rows.map(r=>r.rowKey)),'INCOMPLETE_SOURCE_INVENTORY');
};
// Trusted provisioning boundary. Not exported as an MCP tool. All arguments here
// must come from the local synthetic fixture administrator, not the model.
export function provisionSchool(db,{school,actors,year,start,end}){
  check(str(school)&&str(year)&&day(start)&&day(end)&&start<=end&&Array.isArray(actors),'INVALID_SCHOOL');
  transaction(db,()=>{
    db.prepare('INSERT INTO schools(id,name) VALUES(?,?)').run(school,'Synthetic school');
    db.prepare('INSERT INTO academic_years VALUES(?,?,?,?)').run(school,year,start,end);
    for(const a of actors){check(str(a.actor)&&['operator','approver','reader'].includes(a.role),'INVALID_ROLE');db.prepare('INSERT INTO roles VALUES(?,?,?)').run(school,a.actor,a.role);}
  });
}
export function registerAcademicYear(db,{school,year,start,end}){
  check(str(school)&&str(year)&&day(start)&&day(end)&&start<=end,'INVALID_ACADEMIC_YEAR');
  return transaction(db,()=>{
    check(db.prepare('SELECT 1 FROM schools WHERE id=?').get(school),'ACCESS_DENIED');
    const old=db.prepare('SELECT * FROM academic_years WHERE school_id=? AND id=?').get(school,year);
    if(old){check(old.start===start&&old.end===end,'ACADEMIC_YEAR_CONFLICT');return {year,start,end};}
    check(!db.prepare('SELECT 1 FROM academic_years WHERE school_id=? AND start<=? AND end>=?').get(school,end,start),'ACADEMIC_YEAR_OVERLAP');
    db.prepare('INSERT INTO academic_years VALUES(?,?,?,?)').run(school,year,start,end);
    return {year,start,end};
  });
}
export function registerSyntheticSource(db,{school,sourceKey,version,kind,payload,actors}){
  check(str(school)&&str(sourceKey)&&str(version)&&['roster','month'].includes(kind)&&Array.isArray(actors)&&actors.every(str)&&unique(actors,x=>x),'INVALID_SOURCE');
  const encoded=json(payload);
  check(typeof encoded==='string'&&Buffer.byteLength(encoded)<=8*1024*1024,'SOURCE_TOO_LARGE');
  const id=randomUUID(),fingerprint=hash([kind,payload]);
  return transaction(db,()=>{
    const old=db.prepare('SELECT * FROM sources WHERE school_id=? AND source_key=? AND version=?').get(school,sourceKey,version);
    if(old){
      check(old.fingerprint===fingerprint,'SOURCE_VERSION_CONFLICT');
      const granted=db.prepare('SELECT actor_id FROM source_access WHERE school_id=? AND source_id=? ORDER BY actor_id').all(school,old.id).map(a=>a.actor_id).sort();
      check(isDeepStrictEqual(granted,[...actors].sort()),'SOURCE_ACCESS_CONFLICT');
      return old.id;
    }
    db.prepare('INSERT INTO sources VALUES(?,?,?,?,?,?,?)').run(school,id,sourceKey,version,kind,encoded,fingerprint);
    for(const actor of actors){
      check(db.prepare('SELECT 1 FROM roles WHERE school_id=? AND actor_id=?').get(school,actor),'ACCESS_DENIED');
      db.prepare('INSERT INTO source_access VALUES(?,?,?)').run(school,id,actor);
    }return id;
  });
}
export class SchoolMealsStore {
  #db;#school;#actor;
  constructor(db,{school,actor}){
    check(str(school)&&str(actor),'INVALID_PRINCIPAL');this.#db=db;this.#school=school;this.#actor=actor;
  }
  #one(sql,...args){return this.#db.prepare(sql).get(this.#school,...args);}
  #all(sql,...args){return this.#db.prepare(sql).all(this.#school,...args);}
  #run(sql,...args){return this.#db.prepare(sql).run(this.#school,...args);}
  #role(roles,actor=this.#actor){
    const granted=this.#all('SELECT role FROM roles WHERE school_id=? AND actor_id=?',actor);
    check(granted.some(r=>roles.includes(r.role)),'ACCESS_DENIED');
  }
  #source(id,actor=this.#actor){
    const s=this.#one('SELECT s.* FROM sources s JOIN source_access a ON a.school_id=s.school_id AND a.source_id=s.id WHERE s.school_id=? AND s.id=? AND a.actor_id=?',id,actor);
    check(s,'ACCESS_DENIED');return {...s,data:parse(s.payload)};
  }
  #roster(id,actor=this.#actor){
    const r=this.#one('SELECT * FROM rosters WHERE school_id=? AND id=?',id);
    check(r,'ACCESS_DENIED');this.#source(r.source_id,actor);
    return {...r,entries:this.#all('SELECT * FROM roster_entries WHERE school_id=? AND roster_id=? ORDER BY position',id)};
  }
  #rosterBase(p){
    return this.#one('SELECT coalesce(max(revision),0) AS n FROM rosters WHERE school_id=? AND year_id=? AND category=? AND meal_type=?',p.year,p.category,p.mealType).n;
  }
  #scope(p){
    check(p&&str(p.year)&&str(p.category)&&str(p.mealType)&&day(p.start)&&day(p.end)&&p.start<=p.end,'INVALID_SCOPE');
    const y=this.#one('SELECT * FROM academic_years WHERE school_id=? AND id=?',p.year);
    check(y&&p.start>=y.start&&p.end<=y.end,'SOURCE_OUTSIDE_ACADEMIC_YEAR');
  }
  #classify(p){
    this.#scope(p);inventory(p.inventory,p.rows);
    check(p.rows.every(r=>['student','service'].includes(r.kind)),'UNKNOWN_ROW_KIND');
    const studentKeys=new Set(p.rows.filter(r=>r.kind==='student').map(r=>r.rowKey));
    const decisions=p.identityDecisions??[];
    check(Array.isArray(decisions)&&decisions.every(d=>d&&str(d.rowKey)&&str(d.studentId)&&str(d.ref)&&studentKeys.has(d.rowKey))&&unique(decisions,d=>d.rowKey),'INVALID_IDENTITY_MAPPING');
    const decisionsByRow=index(decisions,d=>d.rowKey);
    const membershipDecisions=p.membershipDecisions??[];
    check(Array.isArray(membershipDecisions)&&membershipDecisions.every(d=>d&&str(d.rowKey)&&Array.isArray(d.segments)&&d.segments.length>0&&d.segments.length<=366&&studentKeys.has(d.rowKey))&&unique(membershipDecisions,d=>d.rowKey),'INVALID_MEMBERSHIP_DECISION');
    const membershipsByRow=index(membershipDecisions,d=>d.rowKey);
    const rows=p.rows.map((r,i)=>({...r,position:i+1})).filter(r=>r.kind==='student').map(r=>{
      const name=norm(r.name),cls=norm(r.class),ns=str(r.namespace)?r.namespace:null,ext=str(r.externalId)?r.externalId:null;
      const externalKnown=ns&&ext?this.#one('SELECT student_id FROM external_ids WHERE school_id=? AND namespace=? AND external_id=?',ns,ext)?.student_id??null:null;
      const decision=decisionsByRow.get(r.rowKey);
      if(decision)check(this.#one('SELECT 1 FROM students WHERE school_id=? AND id=?',decision.studentId)&&(!externalKnown||externalKnown===decision.studentId),'IDENTITY_DECISION_CONFLICT');
      const known=externalKnown??decision?.studentId??null;
      const membershipDecision=membershipsByRow.get(r.rowKey);
      let segments=[{start:p.start,end:p.end,cls,rawClass:str(r.class)?r.class:null,ref:null}];
      if(membershipDecision){
        const given=membershipDecision.segments;
        check(given.every(x=>x&&day(x.start)&&day(x.end)&&x.start<=x.end&&str(x.class)&&str(x.ref)),'INVALID_MEMBERSHIP_DECISION');
        segments=given.map(x=>({start:x.start,end:x.end,cls:norm(x.class),rawClass:x.class,ref:x.ref})).sort((a,b)=>a.start.localeCompare(b.start));
        check(segments[0].start===p.start&&segments.at(-1).end===p.end&&segments.at(-1).cls===cls&&segments.every((x,i)=>i===0||x.start===nextDate(segments[i-1].end,1)),'INVALID_MEMBERSHIP_DECISION');
      }
      return {rowKey:r.rowKey,position:r.position,rawName:str(r.name)?r.name:null,rawClass:str(r.class)?r.class:null,name,cls,ns,ext,known,identityRef:decision?.ref??null,segments,issue:null};
    });
    check(rows.length>0,'EMPTY_ROSTER');
    const externalCounts=new Map(),knownCounts=new Map(),nameCounts=new Map(),namespaceCounts=new Map(),nameExternalCounts=new Map();
    const inc=(m,k)=>m.set(k,(m.get(k)??0)+1),count=(m,k)=>m.get(k)??0;
    for(const r of rows){
      if(r.ext)inc(externalCounts,key(r.ns,r.ext));
      if(r.known)inc(knownCounts,r.known);
      inc(nameCounts,r.name);
      if(r.ext){inc(namespaceCounts,key(r.name,r.ns));inc(nameExternalCounts,json([r.name,r.ns,r.ext]));}
    }
    const ambiguousName=r=>{
      const distinctExternal=r.ext?count(namespaceCounts,key(r.name,r.ns))-count(nameExternalCounts,json([r.name,r.ns,r.ext])):0;
      return count(nameCounts,r.name)-1>distinctExternal;
    };
    // A confirmed name change lives in immutable roster history. Scan that
    // history once, retaining only names requested by this bounded import.
    const pendingNames=new Map(),historicalNames=new Set(),namespaceCache=new Map();
    for(const r of rows)if(r.name&&r.cls&&!r.known&&Boolean(r.ns)===Boolean(r.ext)&&!ambiguousName(r)&&(!r.ext||count(externalCounts,key(r.ns,r.ext))===1))pendingNames.set(r.name,r.ns);
    // Rows of one name that are not already ambiguous share one namespace.
    // Their unknown external IDs differ from every ID of an existing student.
    const hasNamespace=this.#db.prepare('SELECT 1 FROM external_ids WHERE school_id=? AND namespace=? AND student_id=? LIMIT 1');
    if(pendingNames.size)for(const alias of this.#db.prepare(`
      SELECT id AS student_id,normalized AS name,1 AS normalized FROM students WHERE school_id=?
      UNION ALL
      SELECT student_id,name,0 AS normalized FROM roster_entries WHERE school_id=? AND student_id IS NOT NULL AND issue IS NULL
    `).iterate(this.#school,this.#school)){
      const name=alias.normalized?alias.name:norm(alias.name);
      if(!pendingNames.has(name))continue;
      const ns=pendingNames.get(name),cacheKey=key(alias.student_id,ns);
      let distinct=false;
      if(ns){
        distinct=namespaceCache.get(cacheKey);
        if(distinct===undefined){
          distinct=!!hasNamespace.get(this.#school,ns,alias.student_id);
          if(namespaceCache.size>=512)namespaceCache.delete(namespaceCache.keys().next().value);
          namespaceCache.set(cacheKey,distinct);
        }
      }
      if(!distinct){historicalNames.add(name);pendingNames.delete(name);}
      if(!pendingNames.size)break;
    }
    for(const r of rows){
      if(!r.name||!r.cls)r.issue='MISSING_NAME_OR_CLASS';
      else if(Boolean(r.ns)!==Boolean(r.ext))r.issue='INCOMPLETE_EXTERNAL_ID';
      else if(r.ext&&count(externalCounts,key(r.ns,r.ext))>1)r.issue='DUPLICATE_EXTERNAL_ID';
      else if(r.known&&count(knownCounts,r.known)>1)r.issue='DUPLICATE_STUDENT';
      else if(!r.known&&(ambiguousName(r)||historicalNames.has(r.name)))r.issue='IDENTITY_REVIEW_REQUIRED';
      else if(r.known){
        const m=this.#all('SELECT m.*,c.normalized,c.year_id FROM memberships m JOIN classes c ON c.school_id=m.school_id AND c.id=m.class_id WHERE m.school_id=? AND m.student_id=? AND m.start<=? AND m.end>=?',r.known,p.end,p.start);
        // A new confirmed interval may extend the same class/entitlement.
        // Overlap with a different class/year must still be reviewed.
        if(m.some(x=>r.segments.some(seg=>x.start<=seg.end&&x.end>=seg.start&&(x.normalized!==seg.cls||x.year_id!==p.year))))r.issue='MEMBERSHIP_REVIEW_REQUIRED';
      }
    }return rows;
  }
  #monthBase(p){
    return this.#one('SELECT coalesce(max(j.revision),0) AS n FROM periods p JOIN journals j ON j.school_id=p.school_id AND j.period_id=p.id WHERE p.school_id=? AND p.roster_id=? AND p.start=? AND p.end=?',p.rosterId,p.start,p.end).n;
  }
  #monthDocument(source,actor=this.#actor){
    const p=source.data,r=this.#roster(p.rosterId,actor),dates=dateList(p.start,p.end);
    check(p.start>=r.start&&p.end<=r.end,'PERIOD_OUTSIDE_ROSTER');
    if(p.evidenceRevision){
      const e=p.evidenceRevision;
      const base=this.#one('SELECT j.revision,j.source_id,p.roster_id,p.start,p.end FROM journals j JOIN periods p ON p.school_id=j.school_id AND p.id=j.period_id JOIN verified_journals v ON v.school_id=j.school_id AND v.journal_id=j.id WHERE j.school_id=? AND j.id=?',e.baseJournalId);
      check(base&&str(e.ref)&&str(e.actor)&&base.source_id===e.baseSourceVersionId&&base.revision===e.baseRevision&&base.roster_id===p.rosterId&&base.start===p.start&&base.end===p.end,'INVALID_EVIDENCE_BASE');
      this.#source(base.source_id,actor);
      check(this.#monthBase(p)===base.revision,'STALE_EVIDENCE_BASE');
    }
    const rosterKeys=new Set(r.entries.map(e=>e.row_key)),dateSet=new Set(dates);
    check(r.entries.length*dates.length<=100000,'GRID_TOO_LARGE');
    const calendar=p.calendar,observations=p.observations;
    check(Array.isArray(calendar)&&Array.isArray(observations)&&calendar.length<=100000&&observations.length<=100000,'INVALID_MONTH_SOURCE');
    check(calendar.every(c=>c&&rosterKeys.has(c.rowKey)&&dateSet.has(c.date)&&[true,false,null].includes(c.eligible)&&str(c.ref))&&unique(calendar,c=>key(c.rowKey,c.date)),'INVALID_CALENDAR');
    check(observations.every(o=>o&&str(o.studentId)&&str(o.class)&&day(o.date)&&str(o.ref)&&scalar(o.raw)&&['complete','blankIsPresent','nIsAbsence'].every(k=>typeof o[k]==='boolean'))&&unique(observations,o=>o.ref)&&observations.every(o=>o.identityConflict===undefined||o.identityConflict===true&&o.raw===null&&o.complete===false&&str(o.originRef)),'INVALID_OBSERVATIONS');
    const cal=index(calendar,c=>key(c.rowKey,c.date));
    const obs=new Map();
    for(const o of observations){const k=key(o.studentId,o.date),list=obs.get(k)??[];list.push(o);obs.set(k,list);}
    const doc={scope:{roster:r.id,start:p.start,end:p.end,category:r.category,mealType:r.meal_type,unit:'meal-per-student-date'},attendanceDrivesMeal:p.attendanceDrivesMeal===true,target:{id:source.id,readId:source.fingerprint,rows:[]},sources:[]};
    check(typeof p.attendanceDrivesMeal==='boolean','MISSING_ATTENDANCE_RULE');
    if(doc.attendanceDrivesMeal){check(str(p.attendanceRuleRef),'MISSING_ATTENDANCE_RULE');doc.attendanceEvidence=source.id+'/'+p.attendanceRuleRef;}
    const issues=[];
    for(const e of r.entries){
      const name=e.student_id?e.name:'Unresolved '+e.row_key,cls=e.class_name??'Unresolved',row={key:e.row_key,name,class:cls,dates:[],cells:[]},donor={key:'donor/'+e.row_key,name,class:cls,days:[]};
      if(e.student_id){row.studentId=e.student_id;donor.studentId=e.student_id;}
      const memberships=e.student_id?this.#all('SELECT m.*,c.normalized FROM memberships m JOIN classes c ON c.school_id=m.school_id AND c.id=m.class_id WHERE m.school_id=? AND m.student_id=? AND m.start<=? AND m.end>=?',e.student_id,p.end,p.start):[];
      const rights=e.student_id?this.#all('SELECT * FROM entitlements WHERE school_id=? AND student_id=? AND category=? AND meal_type=? AND start<=? AND end>=?',e.student_id,r.category,r.meal_type,p.end,p.start):[];
      for(const date of dates){
        const c=cal.get(key(e.row_key,date)),m=memberships.find(x=>x.start<=date&&x.end>=date),right=rights.some(x=>x.start<=date&&x.end>=date);
        const eligible=e.issue||!m||!right?null:c?.eligible??null;
        row.dates.push({date,eligible,evidence:source.id+'/'+(c?.ref??'unresolved-calendar')});
        row.cells.push({date,ref:'db/'+source.id+'/'+encodeURIComponent(e.row_key)+'/'+date,value:null});
        if(e.student_id&&m){
          const all=obs.get(key(e.student_id,date))??[],ds=all.filter(o=>norm(o.class)===m.normalized);
          if(ds.length===1&&all.length===1&&!all.some(o=>o.identityConflict)){const o=ds[0];donor.days.push({date,ref:source.id+'/'+o.ref,raw:o.raw,complete:o.complete,blankIsPresent:o.blankIsPresent,nIsAbsence:o.nIsAbsence});}
          else if(ds.length||all.length){
            const identityConflict=all.some(o=>o.identityConflict);
            const conflict=all,code=identityConflict?'IDENTITY_DONOR_CONFLICT':ds.length>1?'DUPLICATE_DONOR':'WRONG_CLASS_DONOR';
            const refs=conflict.map(o=>source.id+'/'+o.ref);
            issues.push({rowKey:e.row_key,date,code});
            donor.days.push({date,ref:refs[0],raw:null,complete:false,blankIsPresent:false,nIsAbsence:false,sourceConflict:{code,refs}});
          }
        }
      }
      doc.target.rows.push(row);if(e.student_id)doc.sources.push(donor);
    }
    // Evidence comes only from the registered, versioned trusted source snapshot.
    for(const [field,type] of [['mealFacts','meal'],['corrections','absence']]){
      if(p[field]!==undefined){
        check(Array.isArray(p[field])&&p[field].length<=100000&&p[field].every(f=>f&&rosterKeys.has(f.key)&&dateSet.has(f.date)&&[0,1].includes(f[type])&&str(f.ref))&&unique(p[field],f=>key(f.key,f.date)),'INVALID_EVIDENCE');
        doc[field]=p[field].map(f=>({key:f.key,date:f.date,[type]:f[type],evidence:source.id+'/'+f.ref}));
      }
    }
    if(p.control!==undefined){
      check(p.control&&Number.isSafeInteger(p.control.value)&&p.control.value>=0&&str(p.control.ref),'INVALID_CONTROL');
      const scope=p.control.scope;
      check(scope&&typeof scope==='object'&&!Array.isArray(scope)&&['roster','start','end','category','mealType','unit'].every(k=>typeof scope[k]==='string'&&scope[k].trim().length>0)&&day(scope.start)&&day(scope.end)&&scope.start<=scope.end&&scope.unit==='meal-per-student-date','INVALID_CONTROL');
      doc.control={scope:p.control.scope,value:p.control.value,evidence:source.id+'/'+p.control.ref};
    }
    if(p.forecasts!==undefined){
      check(Array.isArray(p.forecasts)&&p.forecasts.length<=31&&p.forecasts.every(f=>f&&str(f.ref)&&dateSet.has(f.date)&&dateSet.has(f.from)),'INVALID_FORECAST');
      doc.forecasts=p.forecasts.map(f=>({date:f.date,from:f.from,evidence:source.id+'/'+f.ref}));
    }
    const plan=auditMealJournal(doc,'plan');
    return {doc,issues,rows:r.entries.length,cells:plan.expected.reduce((n,x)=>n+x.days.length,0)};
  }
  #linkedAccess(source,actor=this.#actor){
    if(source.kind==='month'){
      this.#roster(source.data.rosterId,actor);
      if(source.data.evidenceRevision)this.#source(source.data.evidenceRevision.baseSourceVersionId,actor);
    }
  }
  // Trusted local administration only. Append evidence to a complete verified
  // monthly snapshot; neither model input nor a new workbook is required.
  registerMealEvidence({baseJournalId,sourceRef,updates,actors}){
    this.#role(['operator']);
    check(str(baseJournalId)&&str(sourceRef)&&updates&&typeof updates==='object'&&!Array.isArray(updates),'INVALID_EVIDENCE_REVISION');
    const allowed=['calendar','mealFacts','corrections','forecasts','control','attendanceDrivesMeal','attendanceRuleRef'];
    const fields=Object.keys(updates);
    check(fields.length>0&&fields.every(k=>allowed.includes(k)),'INVALID_EVIDENCE_REVISION');
    const verified=this.readJournal(baseJournalId);
    check(verified.report,'JOURNAL_NOT_VERIFIED');
    const j=this.#one('SELECT source_id,revision FROM journals WHERE school_id=? AND id=?',baseJournalId);
    const base=this.#source(j.source_id),payload=structuredClone(base.data);
    const rowFields={calendar:f=>key(f.rowKey,f.date),mealFacts:f=>key(f.key,f.date),corrections:f=>key(f.key,f.date),forecasts:f=>f.date};
    for(const field of fields){
      const value=updates[field];
      if(Object.hasOwn(rowFields,field)){
        const getKey=rowFields[field];
        check(Array.isArray(value)&&value.length>0&&value.length<=100000&&value.every(f=>f&&typeof f==='object'&&!Array.isArray(f)&&day(f.date)&&str(f.ref)&&(field==='calendar'?str(f.rowKey):field==='forecasts'?day(f.from):str(f.key)))&&unique(value,getKey),'INVALID_EVIDENCE_REVISION');
        const entries=index(payload[field]??[],getKey);
        for(const entry of value)entries.set(getKey(entry),entry);
        payload[field]=[...entries.values()];
      }else if(field==='control'&&value===null)delete payload.control;
      else payload[field]=value;
    }
    payload.evidenceRevision={baseJournalId,baseSourceVersionId:j.source_id,baseRevision:j.revision,ref:sourceRef,actor:this.#actor};
    check(Array.isArray(actors)&&actors.every(a=>{try{this.#source(j.source_id,a);return true;}catch{return false;}}),'ACCESS_DENIED');
    const sourceKey='meal-evidence:'+baseJournalId,version=hash(payload);
    const prior=this.#one('SELECT id FROM sources WHERE school_id=? AND source_key=? AND version=?',sourceKey,version);
    if(!prior)this.#monthDocument({id:'evidence-preview',fingerprint:version,data:payload});
    const sourceVersionId=registerSyntheticSource(this.#db,{school:this.#school,sourceKey,version,kind:'month',payload,actors});
    return {sourceVersionId,kind:'month',baseJournalId,baseRevision:j.revision};
  }
  #freshSource(source){
    // Evidence revisions are deliberately alternative reviewed decisions
    // anchored to a verified journal head; their existing stale check applies.
    const data=source.data;
    if(data.evidenceRevision)return;
    const fields=source.kind==='roster'?['year','category','mealType','start','end']:['rosterId','start','end'];
    if(!fields.every(k=>str(data[k])))return; // preserve the normal scope validator
    const scope=fields.map(k=>"json_extract(s.payload,'$."+k+"')=json_extract(old.payload,'$."+k+"')").join(' AND ');
    const common="FROM sources old JOIN source_registration_order oo ON oo.school_id=old.school_id AND oo.source_id=old.id JOIN sources s ON s.school_id=old.school_id AND s.kind=old.kind JOIN source_registration_order so ON so.school_id=s.school_id AND so.source_id=s.id AND so.sequence>oo.sequence ";
    const where=" WHERE old.school_id=? AND old.id=? AND "+scope;
    // A later capture of the same logical source supersedes an uncommitted
    // older capture. A newer approved exact-scope revision supersedes even
    // an older capture with a different source key. No filenames or mtimes.
    check(!this.#one("SELECT 1 "+common+where+" AND s.source_key=old.source_key AND json_type(s.payload,'$.evidenceRevision') IS NULL LIMIT 1",source.id),'STALE_SOURCE');
    const committed=source.kind==='roster'?'rosters':'journals';
    check(!this.#one("SELECT 1 "+common+" JOIN "+committed+" c ON c.school_id=s.school_id AND c.source_id=s.id "+where+" LIMIT 1",source.id),'STALE_SOURCE');
  }
  health(){
    this.#role(['operator','approver','reader']);
    const schemaVersion=this.#db.prepare('PRAGMA user_version').get().user_version;
    const journalMode=this.#db.prepare('PRAGMA journal_mode').get().journal_mode;
    const foreignKeys=this.#db.prepare('PRAGMA foreign_keys').get().foreign_keys===1;
    const synchronous=this.#db.prepare('PRAGMA synchronous').get().synchronous;
    return {status:schemaVersion===7&&journalMode==='wal'&&foreignKeys&&synchronous>=2?'ready':'degraded',schemaVersion,journalMode,foreignKeys,synchronous,syntheticOnly:true};
  }
  prepare(sourceId,expectedKind){
    return transaction(this.#db,()=>{
      this.#role(['operator']);const source=this.#source(sourceId);check(expectedKind===undefined||expectedKind===source.kind,'SOURCE_KIND_MISMATCH');this.#linkedAccess(source);
      const prior=this.#one(source.kind==='roster'?'SELECT id FROM rosters WHERE school_id=? AND source_id=?':'SELECT id FROM journals WHERE school_id=? AND source_id=?',sourceId);
      if(prior){
        const verified=source.kind==='roster'||!!this.#one('SELECT 1 FROM verified_journals WHERE school_id=? AND journal_id=?',prior.id);
        const receipt=this.#one('SELECT import_id FROM receipts WHERE school_id=? AND result_id=? AND actor_id=?',prior.id,this.#actor);
        return {status:verified?'committed':'verification-pending',kind:source.kind,versionId:prior.id,...(receipt?{importId:receipt.import_id}:{})};
      }
      this.#freshSource(source);
      const data=source.kind==='roster'?this.#classify(source.data):this.#monthDocument(source);
      const base=source.kind==='roster'?this.#rosterBase(source.data):this.#monthBase(source.data);
      const planHash=hash([source.fingerprint,base,data]);
      const existing=this.#one('SELECT id FROM imports WHERE school_id=? AND actor_id=? AND source_id=? AND base=? AND hash=? ORDER BY id LIMIT 1',this.#actor,sourceId,base,planHash);
      const importId=existing?.id??randomUUID();
      if(!existing)this.#run('INSERT INTO imports VALUES(?,?,?,?,?,?,?,?)',importId,this.#actor,sourceId,source.kind,base,json(data),planHash);
      const issues=source.kind==='roster'?data.filter(r=>r.issue).map(r=>r.issue):data.issues.map(i=>i.code);
      if(source.kind==='month')for(const row of auditMealJournal(data.doc,'plan').expected)for(const d of row.days)if(['U','C'].includes(d.attendance)||['U','C'].includes(d.meal))issues.push('UNRESOLVED_DAY');
      const counts=Object.fromEntries([...new Set(issues)].map(i=>[i,issues.filter(x=>x===i).length]));
      return {status:'staged',kind:source.kind,importId,planHash,rows:source.kind==='roster'?data.length:data.rows,unresolved:issues.length,issues:counts,...(source.kind==='month'?{cells:data.cells}:{})};
    });
  }
  #import(id){const i=this.#one('SELECT * FROM imports WHERE school_id=? AND id=?',id);check(i,'ACCESS_DENIED');return i;}
  preview(id){
    this.#role(['operator','approver']);const i=this.#import(id);
    if(i.actor_id!==this.#actor)this.#role(['approver']);
    this.#linkedAccess(this.#source(i.source_id));
    return {kind:i.kind,planHash:i.hash,payload:parse(i.payload)};
  }
  importIssues(id,offset=0,limit=25){
    check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');
    const {kind,planHash,payload}=this.preview(id);
    const issues=[];
    if(kind==='roster'){
      for(const row of payload)if(row.issue)issues.push({position:row.position,code:row.issue});
    }else{
      const positions=new Map(payload.doc.target.rows.map((r,i)=>[r.key,i+1]));
      for(const i of payload.issues)issues.push({position:positions.get(i.rowKey),date:i.date,code:i.code});
      for(const row of auditMealJournal(payload.doc,'plan').expected)for(const d of row.days){
        if(['U','C'].includes(d.attendance)||['U','C'].includes(d.meal))issues.push({position:positions.get(row.key),date:d.date,code:'UNRESOLVED_DAY',attendance:d.attendance,meal:d.meal});
      }
    }
    return {importId:id,kind,planHash,totalIssues:issues.length,rows:issues.slice(offset,offset+limit),nextOffset:offset+limit<issues.length?offset+limit:null};
  }
  approve(id,planHash){
    return transaction(this.#db,()=>{
      this.#role(['approver']);const i=this.#import(id),source=this.#source(i.source_id);this.#linkedAccess(source);
      check(i.actor_id!==this.#actor,'SEPARATE_APPROVER_REQUIRED');check(i.hash===planHash,'PLAN_HASH_MISMATCH');
      this.#freshSource(source);const base=i.kind==='roster'?this.#rosterBase(source.data):this.#monthBase(source.data);check(base===i.base,'STALE_PLAN');
      const approvalId=randomUUID();this.#run('INSERT INTO approvals VALUES(?,?,?,?,?,?,NULL)',approvalId,id,this.#actor,planHash,Date.now()+900000);
      return {approvalId};
    });
  }
  #writeRoster(source,rows,base,approver){
    const p=source.data,id=randomUUID(),status=rows.some(r=>r.issue)?'partial':'approved';
    this.#run('INSERT INTO rosters VALUES(?,?,?,?,?,?,?,?,?,?,?)',id,source.id,p.year,p.category,p.mealType,p.start,p.end,base+1,status,approver);
    for(const r of rows){
      let sid=null,cid=null;
      if(!r.issue){
        sid=r.known??randomUUID();
        if(!r.known)this.#run('INSERT INTO students VALUES(?,?,?,?)',sid,r.rawName,r.name);
        if(r.ext&&!this.#one('SELECT 1 FROM external_ids WHERE school_id=? AND namespace=? AND external_id=?',r.ns,r.ext))this.#run('INSERT INTO external_ids VALUES(?,?,?,?)',r.ns,r.ext,sid);
        for(const seg of r.segments){
          let c=this.#one('SELECT id FROM classes WHERE school_id=? AND year_id=? AND normalized=?',p.year,seg.cls);
          if(!c){c={id:randomUUID()};this.#run('INSERT INTO classes VALUES(?,?,?,?,?)',c.id,p.year,seg.cls,seg.rawClass);}
          cid=c.id; // final segment is the class displayed in the roster
          const memberships=this.#all('SELECT * FROM memberships WHERE school_id=? AND student_id=? AND start<=? AND end>=?',sid,seg.end,seg.start);
          check(memberships.every(m=>m.class_id===cid),'MEMBERSHIP_REVIEW_REQUIRED');
          for(const gap of uncoveredIntervals(seg.start,seg.end,memberships))this.#run('INSERT INTO memberships VALUES(?,?,?,?,?,?,?)',sid,cid,gap.start,gap.end,source.id,r.rowKey);
        }
        const rights=this.#all('SELECT * FROM entitlements WHERE school_id=? AND student_id=? AND category=? AND meal_type=? AND start<=? AND end>=?',sid,p.category,p.mealType,p.end,p.start);
        for(const gap of uncoveredIntervals(p.start,p.end,rights))this.#run('INSERT INTO entitlements VALUES(?,?,?,?,?,?,?,?)',sid,p.category,p.mealType,gap.start,gap.end,source.id,r.rowKey);
      }
      this.#run('INSERT INTO roster_entries VALUES(?,?,?,?,?,?,?,?,?)',id,r.rowKey,r.position,r.rawName,r.rawClass,sid,cid,r.issue);
    }return id;
  }
  #writeMonth(source,data,base){
    const p=source.data,id=randomUUID();
    let period=this.#one('SELECT id FROM periods WHERE school_id=? AND roster_id=? AND start=? AND end=?',p.rosterId,p.start,p.end);
    if(!period){period={id:randomUUID()};this.#run('INSERT INTO periods VALUES(?,?,?,?,?)',period.id,p.rosterId,p.start,p.end);}
    this.#run('INSERT INTO journals VALUES(?,?,?,?,?,?)',id,period.id,source.id,base+1,json(data.doc));
    const plan=auditMealJournal(data.doc,'plan');
    for(const r of plan.expected)for(const d of r.days)this.#run('INSERT INTO journal_cells VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',id,r.key,d.date,json(d.value),d.formula,d.ref,d.attendance,d.meal,d.mealOrigin,d.evidence,d.reason,d.eligible===null?null:Number(d.eligible));
    for(const i of data.issues)this.#run('INSERT INTO journal_issues VALUES(?,?,?,?,?)',id,i.rowKey,i.date,i.code);
    return id;
  }
  commit({importId,planHash,approvalId,idempotencyKey}){
    check(str(importId)&&str(approvalId)&&typeof planHash==='string'&&/^[a-f0-9]{64}$/.test(planHash)&&typeof idempotencyKey==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(idempotencyKey),'INVALID_COMMIT');
    const result=transaction(this.#db,()=>{
      this.#role(['operator']);const i=this.#import(importId);check(i.actor_id===this.#actor,'ACCESS_DENIED');
      const source=this.#source(i.source_id);this.#linkedAccess(source);
      const old=this.#one('SELECT * FROM receipts WHERE school_id=? AND actor_id=? AND retry_key=?',this.#actor,idempotencyKey);
      if(old){check(old.import_id===importId&&old.hash===planHash&&old.approval_id===approvalId,'IDEMPOTENCY_CONFLICT');return {id:old.result_id,kind:i.kind,importId};}
      check(i.hash===planHash,'PLAN_HASH_MISMATCH');
      const a=this.#one('SELECT * FROM approvals WHERE school_id=? AND id=? AND import_id=?',approvalId,importId);
      check(a&&a.hash===planHash&&a.consumed===null&&a.expires>Date.now()&&a.actor_id!==this.#actor,'APPROVAL_REQUIRED');
      this.#role(['approver'],a.actor_id);this.#linkedAccess(this.#source(i.source_id,a.actor_id),a.actor_id);
      const base=i.kind==='roster'?this.#rosterBase(source.data):this.#monthBase(source.data);
      check(base===i.base,'STALE_PLAN');this.#freshSource(source);
      const data=i.kind==='roster'?this.#classify(source.data):this.#monthDocument(source);
      check(hash([source.fingerprint,base,data])===i.hash,'STALE_PLAN');
      const id=i.kind==='roster'?this.#writeRoster(source,data,base,a.actor_id):this.#writeMonth(source,data,base);
      this.#db.prepare('UPDATE approvals SET consumed=? WHERE school_id=? AND id=?').run(Date.now(),this.#school,approvalId);
      this.#run('INSERT INTO receipts VALUES(?,?,?,?,?,?,?)',this.#actor,idempotencyKey,importId,approvalId,planHash,id);
      this.#run('INSERT INTO audit VALUES(?,?,?,?,?,?)',randomUUID(),this.#actor,'commit_'+i.kind,id,Date.now());
      return {id,kind:i.kind,importId};
    });
    try{return this.#finish(result);}catch{fail('COMMIT_READBACK_UNVERIFIED_RETRY_SAME_KEY');}
  }
  #finish(result){
    if(result.kind==='roster'){
      const actual=this.readRoster(result.id),stage=parse(this.#import(result.importId).payload);
      check(actual.entries.length===stage.length&&actual.unresolved===stage.filter(r=>r.issue).length&&actual.status===(actual.unresolved?'partial':'approved'),'READBACK_MISMATCH');
      for(let i=0;i<stage.length;i++){
        const s=stage[i],a=actual.entries[i];
        check(a.rowKey===s.rowKey&&a.position===s.position&&a.name===s.rawName&&a.class===s.rawClass&&a.issue===s.issue&&(s.issue?a.studentId===null:!!a.studentId&&(!s.known||a.studentId===s.known)),'READBACK_MISMATCH');
      }
      return actual;
    }
    return this.#verifyJournal(result.id);
  }
  readRoster(id){
    this.#role(['reader','operator','approver']);const r=this.#roster(id);
    return {versionId:r.id,version:r.revision,status:r.status,rows:r.entries.length,unresolved:r.entries.filter(e=>e.issue).length,entries:r.entries.map(e=>({rowKey:e.row_key,position:e.position,name:e.name,class:e.class_name,studentId:e.student_id,issue:e.issue}))};
  }
  // Trusted adapter only: external identifiers are never returned by MCP.
  readRosterForImport(id){
    this.#role(['operator']);
    const roster=this.readRoster(id);
    const scope=this.#one('SELECT year_id,start,end FROM rosters WHERE school_id=? AND id=?',id);
    return {...roster,entries:roster.entries.map(e=>({...e,
      externalIds:e.studentId?this.#all('SELECT namespace,external_id AS externalId FROM external_ids WHERE school_id=? AND student_id=? ORDER BY namespace,external_id',e.studentId):[],
      memberships:e.studentId?this.#all('SELECT m.start,m.end,c.name AS class FROM memberships m JOIN classes c ON c.school_id=m.school_id AND c.id=m.class_id WHERE m.school_id=? AND m.student_id=? AND c.year_id=? AND m.start<=? AND m.end>=? ORDER BY m.start',e.studentId,scope.year_id,scope.end,scope.start):[]
    }))};
  }
  #journal(id){
    const j=this.#one('SELECT j.*,p.roster_id FROM journals j JOIN periods p ON p.school_id=j.school_id AND p.id=j.period_id WHERE j.school_id=? AND j.id=?',id);
    check(j,'ACCESS_DENIED');this.#source(j.source_id);const roster=this.#roster(j.roster_id);
    const doc=parse(j.document),cells=this.#all('SELECT * FROM journal_cells WHERE school_id=? AND journal_id=? ORDER BY row_key,day',id);
    const expected=auditMealJournal(doc,'plan').expected;
    check(cells.length===expected.reduce((n,r)=>n+r.days.length,0),'READBACK_MISMATCH');
    const actual=index(cells,c=>key(c.row_key,c.day));
    doc.readback={id:doc.target.id,readId:randomUUID(),rows:roster.entries.map((e,i)=>{
      const r=expected[i];check(r&&r.key===e.row_key&&(r.studentId??null)===e.student_id&&r.name===(e.student_id?e.name:'Unresolved '+e.row_key)&&r.class===(e.class_name??'Unresolved'),'READBACK_MISMATCH');
      return {key:e.row_key,name:r.name,class:r.class,studentId:e.student_id,cells:r.days.map(d=>{
        const c=actual.get(key(e.row_key,d.date));check(c&&c.attendance===d.attendance&&c.meal===d.meal&&c.origin===d.mealOrigin&&c.evidence===d.evidence&&c.reason===d.reason&&c.eligible===(d.eligible===null?null:Number(d.eligible)),'READBACK_MISMATCH');
        return {date:c.day,ref:c.ref,value:parse(c.value),formula:c.formula};
      })};
    })};
    return {j,doc,cells};
  }
  #verifyJournal(id){
    this.#role(['operator']);const first=this.#journal(id),verified=auditMealJournal(first.doc,'verify');
    transaction(this.#db,()=>{this.#role(['operator']);this.#journal(id);this.#run('INSERT OR IGNORE INTO journal_reports VALUES(?,?,?)',id,json(verified.report));});
    const second=this.#journal(id),saved=this.#one('SELECT report FROM journal_reports WHERE school_id=? AND journal_id=?',id);
    second.doc.reportReadback={readId:randomUUID(),ref:'db/report/'+id,value:parse(saved.report)};
    const final=auditMealJournal(second.doc,'finalize');
    transaction(this.#db,()=>{this.#role(['operator']);this.#journal(id);this.#run('INSERT OR IGNORE INTO verified_journals VALUES(?,?,?)',id,final.status);});
    return this.readJournal(id);
  }
  readJournal(id){
    this.#role(['operator','approver','reader']);return this.#readJournalState(id,this.#journal(id));
  }
  #readJournalState(id,{j,doc}){
    const saved=this.#one('SELECT r.report,v.status FROM journal_reports r JOIN verified_journals v ON v.school_id=r.school_id AND v.journal_id=r.journal_id WHERE r.school_id=? AND r.journal_id=?',id);
    if(!saved)return {versionId:id,revision:j.revision,status:'verification-pending'};
    doc.reportReadback={readId:randomUUID(),ref:'db/report/'+id,value:parse(saved.report)};
    const final=auditMealJournal(doc,'finalize');check(final.status===saved.status,'READBACK_MISMATCH');
    return {versionId:id,revision:j.revision,status:final.status,report:final.report,issues:final.issues};
  }
  runStatus(id){
    this.#role(['operator','approver','reader']);
    const i=this.#one('SELECT * FROM imports WHERE school_id=? AND id=?',id);
    check(i,'ACCESS_DENIED');this.#linkedAccess(this.#source(i.source_id));
    if(i.actor_id!==this.#actor)this.#role(['approver','reader']);
    const receipt=this.#one('SELECT result_id FROM receipts WHERE school_id=? AND import_id=?',id);
    const payload=parse(i.payload);
    const verified=receipt&&(i.kind==='roster'||!!this.#one('SELECT 1 FROM verified_journals WHERE school_id=? AND journal_id=?',receipt.result_id));
    return {importId:id,kind:i.kind,status:receipt?(verified?'committed':'verification-pending'):'staged',versionId:receipt?.result_id??null,rows:i.kind==='roster'?payload.length:payload.rows};
  }
  verifyImport(id){
    this.#role(['operator']);
    const i=this.#import(id);check(i.actor_id===this.#actor,'ACCESS_DENIED');
    this.#linkedAccess(this.#source(i.source_id));
    const receipt=this.#one('SELECT result_id FROM receipts WHERE school_id=? AND import_id=? AND actor_id=?',id,this.#actor);
    check(receipt,'IMPORT_NOT_COMMITTED');
    try{return this.#finish({id:receipt.result_id,kind:i.kind,importId:id});}
    catch{fail('COMMIT_READBACK_UNVERIFIED_RETRY_SAME_KEY');}
  }
  listSources(kind,offset=0,limit=25){
    this.#role(['operator','approver','reader']);
    check(kind===undefined||['roster','month'].includes(kind),'SOURCE_KIND_MISMATCH');
    check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');
    const rows=this.#all(`SELECT s.id AS sourceVersionId,s.kind,
      json_extract(s.payload,'$.start') AS start,json_extract(s.payload,'$.end') AS end,
      CASE WHEN s.kind='roster' THEN json_extract(s.payload,'$.year') ELSE linked.year_id END AS year,
      CASE WHEN s.kind='roster' THEN json_extract(s.payload,'$.category') ELSE linked.category END AS category,
      CASE WHEN s.kind='roster' THEN json_extract(s.payload,'$.mealType') ELSE linked.meal_type END AS mealType,
      linked.id AS rosterId,coalesce(r.id,j.id) AS versionId,
      CASE WHEN r.id IS NOT NULL OR v.journal_id IS NOT NULL THEN 'committed'
           WHEN j.id IS NOT NULL THEN 'verification-pending' ELSE 'registered' END AS status
      FROM sources s JOIN source_access a ON a.school_id=s.school_id AND a.source_id=s.id
      LEFT JOIN rosters linked ON s.kind='month' AND linked.school_id=s.school_id AND linked.id=json_extract(s.payload,'$.rosterId')
      LEFT JOIN rosters r ON r.school_id=s.school_id AND r.source_id=s.id
      LEFT JOIN journals j ON j.school_id=s.school_id AND j.source_id=s.id
      LEFT JOIN verified_journals v ON v.school_id=j.school_id AND v.journal_id=j.id
      WHERE s.school_id=? AND a.actor_id=? AND (? IS NULL OR s.kind=?)
        AND (s.kind='roster' OR EXISTS(SELECT 1 FROM source_access ra WHERE ra.school_id=linked.school_id AND ra.source_id=linked.source_id AND ra.actor_id=a.actor_id))
      ORDER BY start DESC,end DESC,s.kind,s.id LIMIT ? OFFSET ?`,this.#actor,kind??null,kind??null,limit+1,offset);
    return {rows:rows.slice(0,limit),nextOffset:rows.length>limit?offset+limit:null};
  }
  listRosters(offset=0,limit=25){
    this.#role(['operator','approver','reader']);
    check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');
    const rows=this.#all('SELECT r.id AS versionId,r.year_id AS year,r.category,r.meal_type AS mealType,r.start,r.end,r.revision,r.status FROM rosters r JOIN source_access a ON a.school_id=r.school_id AND a.source_id=r.source_id WHERE r.school_id=? AND a.actor_id=? ORDER BY r.end DESC,r.year_id,r.category,r.meal_type,r.revision DESC,r.id LIMIT ? OFFSET ?',this.#actor,limit+1,offset);
    return {rows:rows.slice(0,limit),nextOffset:rows.length>limit?offset+limit:null};
  }
  listJournals(rosterId,offset=0,limit=25){
    this.#role(['operator','approver','reader']);this.#roster(rosterId);
    check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');
    const rows=this.#all("SELECT j.id AS versionId,j.revision,p.start,p.end,coalesce(v.status,'verification-pending') AS status FROM journals j JOIN periods p ON p.school_id=j.school_id AND p.id=j.period_id JOIN source_access a ON a.school_id=j.school_id AND a.source_id=j.source_id LEFT JOIN verified_journals v ON v.school_id=j.school_id AND v.journal_id=j.id WHERE j.school_id=? AND p.roster_id=? AND a.actor_id=? ORDER BY p.end DESC,j.revision DESC,j.id LIMIT ? OFFSET ?",rosterId,this.#actor,limit+1,offset);
    return {rows:rows.slice(0,limit),nextOffset:rows.length>limit?offset+limit:null};
  }
  rosterPage(id,offset=0,limit=25){
    check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');
    const {entries,...summary}=this.readRoster(id);
    return {...summary,entries:entries.slice(offset,offset+limit).map(({rowKey,position,studentId,issue})=>({rowKey,position,studentId,issue})),nextOffset:offset+limit<entries.length?offset+limit:null};
  }
  classSummary(id,offset=0,limit=25){
    check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');
    const result=this.readJournal(id);check(result.report,'JOURNAL_NOT_VERIFIED');
    const attendance={A:'absences',P:'visits',U:'attendanceUnknown',C:'attendanceConflicts',X:'excluded'};
    const meals={M:'meals',N:'nonMeals',U:'mealUnknown',C:'mealConflicts',X:'mealExcluded'};
    const fields=[...Object.values(attendance),...Object.values(meals),'directMeals','attendanceBasedMeals'];
    const zero=()=>Object.fromEntries(fields.map(k=>[k,0]));
    const summarize=t=>({...t,fullVisits:t.attendanceUnknown||t.attendanceConflicts?null:t.visits,fullMeals:t.mealUnknown||t.mealConflicts?null:t.meals});
    const rows=this.#all(`SELECT g.day,g.attendance,g.meal,g.origin,c.id AS classId,c.name AS className
      FROM journal_cells g JOIN journals j ON j.school_id=g.school_id AND j.id=g.journal_id
      JOIN periods p ON p.school_id=j.school_id AND p.id=j.period_id
      JOIN rosters r ON r.school_id=p.school_id AND r.id=p.roster_id
      JOIN roster_entries e ON e.school_id=r.school_id AND e.roster_id=r.id AND e.row_key=g.row_key
      LEFT JOIN memberships m ON m.school_id=e.school_id AND m.student_id=e.student_id AND m.start<=g.day AND m.end>=g.day
      LEFT JOIN classes c ON c.school_id=m.school_id AND c.id=m.class_id AND c.year_id=r.year_id
      WHERE g.school_id=? AND g.journal_id=? ORDER BY g.day,c.id`,id);
    const groups=new Map(),totals=zero();
    for(const row of rows){
      const group=groups.get(row.classId)??{classId:row.classId,className:row.className,totals:zero(),dates:new Map()};
      const daily=group.dates.get(row.day)??zero();
      for(const t of [daily,group.totals,totals]){
        t[attendance[row.attendance]]++;t[meals[row.meal]]++;
        if(row.meal==='M')t[row.origin==='direct'?'directMeals':'attendanceBasedMeals']++;
      }
      group.dates.set(row.day,daily);groups.set(row.classId,group);
    }
    check(fields.every(k=>totals[k]===result.report.totals[k]),'READBACK_MISMATCH');
    const sorted=[...groups.values()].sort((a,b)=>(a.className??'').localeCompare(b.className??'')||(a.classId??'').localeCompare(b.classId??''));
    return {versionId:id,status:result.status,totalClasses:sorted.length,totals:summarize(totals),rows:sorted.slice(offset,offset+limit).map(g=>({classId:g.classId,className:g.className,totals:summarize(g.totals),byDate:[...g.dates].map(([date,t])=>({date,...summarize(t)}))})),nextOffset:offset+limit<sorted.length?offset+limit:null};
  }
  journalPage(id,offset=0,limit=25){
    check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');
    this.#role(['operator','approver','reader']);const state=this.#journal(id),result=this.#readJournalState(id,state);
    if(!result.report)return result;
    const {j,doc,cells}=state,rows=doc.readback.rows.slice(offset,offset+limit);
    const keys=new Set(rows.map(r=>r.key));
    const byKey=new Map();
    for(const c of cells)if(keys.has(c.row_key)){
      const list=byKey.get(c.row_key)??[];list.push({date:c.day,attendance:c.attendance,meal:c.meal,origin:c.origin,eligible:c.eligible===null?null:!!c.eligible,reason:c.reason});byKey.set(c.row_key,list);
    }
    const {byStudent,...report}=result.report,studentTotals=index(byStudent,s=>s.key);
    // Older v1 journals have the source conflict list in immutable staging.
    // The new relational table is a convenience; never invent missing evidence.
    const committed=this.#one('SELECT i.payload FROM imports i JOIN receipts r ON r.school_id=i.school_id AND r.import_id=i.id WHERE i.school_id=? AND r.result_id=?',id);
    const sourceIssues=committed?parse(committed.payload).issues:[];
    return {versionId:id,revision:j.revision,status:result.status,report:{...report,forecast:{totals:report.forecast.totals,cells:report.forecast.cells.filter(c=>keys.has(c.key))}},totalRows:doc.readback.rows.length,rows:rows.map(r=>({key:r.key,studentId:r.studentId,days:byKey.get(r.key),totals:studentTotals.get(r.key)})),issues:result.issues.filter(i=>keys.has(i.key)),sourceIssues:sourceIssues.filter(i=>keys.has(i.rowKey)),nextOffset:offset+limit<doc.readback.rows.length?offset+limit:null};
  }
}
