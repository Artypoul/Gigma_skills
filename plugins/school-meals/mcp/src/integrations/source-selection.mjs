import {classKey} from './workbook-discovery.mjs';
const check=(x,c)=>{if(!x)throw Error(c);};
const key=(a,b)=>JSON.stringify([a,b]);
export function datesFor(start,end){
 const day=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x;
 check(day(start)&&day(end)&&start<=end,'INVALID_PERIOD');
 const days=[];for(let t=Date.parse(start);t<=Date.parse(end);t+=86400000){check(days.length<31,'PERIOD_TOO_LONG');days.push(new Date(t).toISOString().slice(0,10));}
 return days;
}
export function requiredCoverage(roster,start,end){
 const dates=datesFor(start,end),map=new Map();let unassigned=0;
 check(roster.entries.length*dates.length<=100000,'GRID_TOO_LARGE');
 for(const e of roster.entries)for(const date of dates){
   const cls=e.studentId&&!e.issue?e.memberships.find(m=>m.start<=date&&m.end>=date)?.class:null;
   if(!cls){unassigned++;continue;}
   const k=key(classKey(cls),date),r=map.get(k)??{className:cls,date,pupils:0};r.pupils++;map.set(k,r);
 }
 return {required:[...map.values()].sort((a,b)=>a.className.localeCompare(b.className)||a.date.localeCompare(b.date)),unassigned};
}
export function coverageFor(entries,requirements,onlyIds){
 const relevant=entries.filter(e=>e.status==='profiled'&&e.profile.kind==='attendance'&&(!onlyIds||onlyIds.has(e.fileId)));
 const candidates=new Map(),needed=new Set(requirements.required.map(r=>key(classKey(r.className),r.date)));let associations=0;
 for(const e of relevant){
   for(const s of e.profile.sheets)for(const b of s.blocks)for(const cls of b.classes)for(const {date} of b.dateHeaders){
     const k=key(classKey(cls),date);if(!needed.has(k))continue;
     let ids=candidates.get(k);if(!ids){ids=new Set();candidates.set(k,ids);}
     if(!ids.has(e.fileId)){check(++associations<=100000,'SELECTION_TOO_LARGE');ids.add(e.fileId);}
   }
 }
 const rows=requirements.required.map(r=>{
   const ids=[...(candidates.get(key(classKey(r.className),r.date))??[])].sort();
   return {...r,fileIds:ids,status:ids.length===0?'missing':ids.length===1?'covered':'conflict'};
 });
 const fileIds=[...new Set(rows.flatMap(r=>r.fileIds))].sort();
 const counts={required:rows.length,covered:0,missing:0,conflict:0,unassignedPupilDays:requirements.unassigned};
 for(const r of rows)counts[r.status]++;
 return {rows,fileIds,counts};
}
