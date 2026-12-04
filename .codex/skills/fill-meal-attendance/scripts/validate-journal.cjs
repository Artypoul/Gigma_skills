"use strict";

// Deterministic school-meal journal contract. No network or spreadsheet writes.
function auditMealJournal(doc, mode = "verify") {
  const assert = (ok,msg) => {if(!ok)throw new Error(msg);};
  const nonempty = v => typeof v==="string"&&v.trim().length>0;
  const object = (v,label) => {assert(v&&typeof v==="object"&&!Array.isArray(v),`${label}: object required`);return v;};
  const array = (v,label) => {assert(Array.isArray(v),`${label}: array required`);return v;};
  const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
  const iso = v => typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&!Number.isNaN(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
  const norm = v => v.trim().normalize("NFC").toLowerCase().replace(/ё/g,"е").replace(/\s+/g," ");
  const empty = v => v===null||v==="";
  const scalar = v => v===null||typeof v==="string"||typeof v==="number"&&Number.isFinite(v);
  const index = (list,key,label) => {
    const m=new Map();
    for(const item of list){object(item,label);const k=key(item);assert(nonempty(k),`${label}: missing key`);assert(!m.has(k),`${label}: duplicate ${k}`);m.set(k,item);}
    return m;
  };
  const nmark=(v,allowed)=>typeof v==="string"&&norm(v)==="н"&&allowed;
  const digit=v=>typeof v==="string"&&/^[1-8]$/.test(v.trim())?Number(v.trim()):v;
  const lesson=(v,blankKnown,nKnown)=>{
    if(empty(v))return blankKnown?0:null;
    const n=digit(v);
    if(Number.isInteger(n)&&n>=1&&n<=8||nmark(v,nKnown))return 1;
    return null;
  };
  const formMark=v=>{
    const n=digit(v);
    if(n===1||nmark(v,doc.targetNIsAbsence===true))return 1;
    if(doc.targetLessonCounts===true&&Number.isInteger(n)&&n>=2&&n<=8)return 1;
    return null;
  };
  const scopeKeys=["roster","start","end","category","mealType","unit"];
  const validateScope=s=>{object(s,"scope");for(const k of scopeKeys)assert(nonempty(s[k]),`scope.${k} required`);assert(iso(s.start)&&iso(s.end)&&s.start<=s.end,"scope dates invalid");assert(s.unit==="meal-per-student-date","one meal type per run required");};
  const sameScope=(a,b)=>scopeKeys.every(k=>a[k]===b[k]);
  const checkDate=(d,label)=>assert(iso(d)&&d>=doc.scope.start&&d<=doc.scope.end,`${label}: invalid/out-of-period date`);
  const student=(s,label)=>{assert(nonempty(s.name)&&nonempty(s.class),`${label}: name/class required`);if(own(s,"studentId"))assert(nonempty(s.studentId),`${label}: invalid studentId`);};
  const keyDate=(k,d)=>JSON.stringify([k,d]);
  const eq=(a,b)=>{
    if(Object.is(a,b))return true;
    if(!a||!b||typeof a!=="object"||typeof b!=="object"||Array.isArray(a)!==Array.isArray(b))return false;
    const ka=Object.keys(a),kb=Object.keys(b);
    return ka.length===kb.length&&ka.every(k=>own(b,k)&&eq(a[k],b[k]));
  };
  assert(["plan","verify","finalize"].includes(mode),"unknown mode");
  object(doc,"input");validateScope(doc.scope);
  assert(typeof doc.attendanceDrivesMeal==="boolean","attendanceDrivesMeal must be explicit");
  if(doc.attendanceDrivesMeal)assert(nonempty(doc.attendanceEvidence),"attendance-to-meal rule needs evidence");
  for(const [flag,evidence] of [["targetLessonCounts","targetLessonEvidence"],["targetNIsAbsence","targetNEvidence"]]){
    if(own(doc,flag))assert(typeof doc[flag]==="boolean",`${flag}: boolean required`);
    if(doc[flag]===true)assert(nonempty(doc[evidence]),`${flag}: evidence required`);
  }
  const target=object(doc.target,"target");
  assert(nonempty(target.id)&&nonempty(target.readId),"target ID/readId required");
  const roster=array(target.rows,"target.rows");
  assert(roster.length>0,"empty target roster");
  const rosterIndex=index(roster,r=>r.key,"target roster");
  const sourceIndex=index(array(doc.sources,"sources"),s=>s.key,"source roster");
  const sourceAddresses=new Set(),normalized=new Map();
  let normalizedCount=0,sourceAbsenceCount=0;
  // 1. Normalize source cells; never sum lesson counts.
  for(const s of sourceIndex.values()){
    student(s,"source student");const dates=new Map();
    for(const d of array(s.days,"source days")){
      object(d,"source day");assert(iso(d.date),"source date invalid");
      assert(nonempty(d.ref)&&own(d,"raw")&&scalar(d.raw),"source cell ref/raw required");
      assert(!sourceAddresses.has(d.ref),`duplicate source cell ${d.ref}`);sourceAddresses.add(d.ref);
      for(const f of ["complete","blankIsPresent","nIsAbsence"])assert(typeof d[f]==="boolean",`source day ${f} required`);
      if(d.date<doc.scope.start||d.date>doc.scope.end)continue;
      assert(!dates.has(d.date),`duplicate source student/date ${s.key}/${d.date}`);
      let conflict=null;
      if(own(d,"sourceConflict")){
        const c=object(d.sourceConflict,"source conflict");
        assert(["DUPLICATE_DONOR","WRONG_CLASS_DONOR","IDENTITY_DONOR_CONFLICT"].includes(c.code)&&d.complete===false&&d.raw===null,"invalid source conflict");
        const refs=array(c.refs,"source conflict references");
        assert(refs.length>=(c.code==="DUPLICATE_DONOR"?2:1)&&refs[0]===d.ref&&refs.every(nonempty)&&new Set(refs).size===refs.length,"invalid source conflict references");
        for(const ref of refs.slice(1)){assert(!sourceAddresses.has(ref),"duplicate source conflict reference");sourceAddresses.add(ref);}
        conflict=c.code;
      }
      const mark=d.complete?lesson(d.raw,d.blankIsPresent,d.nIsAbsence):null;
      dates.set(d.date,{mark,ref:d.ref,conflict});normalizedCount++;if(mark===1)sourceAbsenceCount++;
    }
    normalized.set(s.key,dates);
  }
  // 2. Freeze the complete original target roster and independent header dates.
  const mappings=new Map(),usedSources=new Set(),targetAddresses=new Set(),targetDays=new Map();
  for(const r of roster){
    student(r,"target student");
    const dates=index(array(r.dates,"target header dates"),d=>d.date,"target header dates");
    assert(dates.size>0,`no header dates ${r.key}`);
    for(const d of dates.values()){checkDate(d.date,"target header");assert(d.eligible===true||d.eligible===false||d.eligible===null,"eligible must be true/false/null");assert(nonempty(d.evidence),"calendar evidence required");}
    const cells=index(array(r.cells,"target cells"),c=>c.date,"target cells");
    assert(cells.size===dates.size&&[...dates.keys()].every(k=>cells.has(k)),`incomplete target grid ${r.key}`);
    for(const c of cells.values()){
      assert(nonempty(c.ref)&&own(c,"value")&&scalar(c.value),"target cell ref/value required");
      if(own(c,"formula"))assert(c.formula===null||typeof c.formula==="string"&&c.formula.startsWith("="),"target formula invalid");
      assert(!targetAddresses.has(c.ref),`duplicate target cell ${c.ref}`);targetAddresses.add(c.ref);
    }
    targetDays.set(r.key,{dates,cells});
    const candidates=[...sourceIndex.values()].filter(s=>{
      if(r.studentId&&s.studentId)return r.studentId===s.studentId;
      return norm(r.name)===norm(s.name)&&norm(r.class)===norm(s.class);
    });
    let matched=null;
    if(own(r,"sourceKey")){
      assert(nonempty(r.sourceKey)&&nonempty(r.matchEvidence),"explicit match needs evidence");
      matched=sourceIndex.get(r.sourceKey);assert(matched,"explicit source not found");
      assert(!(r.studentId&&matched.studentId&&r.studentId!==matched.studentId),"conflicting stable student IDs");
    }else if(candidates.length===1){matched=candidates[0];}
    if(matched){assert(!usedSources.has(matched.key),`source reused for two target rows: ${matched.key}`);usedSources.add(matched.key);}
    mappings.set(r.key,matched?.key??null);
  }
  const eventKey=(c,label)=>{
    assert(rosterIndex.has(c.key),`${label} outside roster`);checkDate(c.date,label);
    assert(targetDays.get(c.key).cells.has(c.date),`${label} outside target grid`);
    assert(nonempty(c.evidence),`${label} requires specific evidence`);return keyDate(c.key,c.date);
  };
  const corrections=index(array(doc.corrections??[],"corrections"),c=>{
    const k=eventKey(c,"correction");assert(targetDays.get(c.key).dates.get(c.date).eligible===true,"correction on excluded/unknown day");
    assert(c.absence===0||c.absence===1,"correction absence must be 0 or 1");return k;
  },"corrections");
  const mealFacts=index(array(doc.mealFacts??[],"mealFacts"),c=>{
    const k=eventKey(c,"meal fact");assert(c.meal===0||c.meal===1,"meal fact must be 0 or 1");return k;
  },"meal facts");
  const forecasts=index(array(doc.forecasts??[],"forecasts"),f=>{
    checkDate(f.date,"forecast");checkDate(f.from,"forecast source");assert(f.from<f.date&&nonempty(f.evidence),"forecast needs earlier source date and user evidence");return f.date;
  },"forecasts");
  // 3. Plan individual factual writes; preserve unsupported/conflicting existing marks.
  const expected=[],updates=[],byKeyDate=new Map();
  for(const r of roster){
    const {dates,cells}=targetDays.get(r.key),sourceKey=mappings.get(r.key),src=sourceKey?normalized.get(sourceKey):null;
    const days=[];
    for(const d of dates.values()){
      const c=cells.get(d.date),code=keyDate(r.key,d.date),correction=corrections.get(code),fact=mealFacts.get(code),donor=src?.get(d.date),raw=donor?.mark??null;
      const old=c.value,oldMark=formMark(old),formula=c.formula??null;
      let value=old,attendance="U",reason="unconfirmed source cell",evidence=donor?.ref??null;
      if(d.eligible===false){attendance="X";reason="excluded";}
      else if(d.eligible===null){reason="unknown calendar";}
      else if(correction){
        attendance=correction.absence?"A":"P";reason="confirmed correction";evidence=correction.evidence;value=correction.absence?1:null;
      }else if(donor?.conflict){
        attendance="C";reason=donor.conflict==="DUPLICATE_DONOR"?"duplicate donor":donor.conflict==="WRONG_CLASS_DONOR"?"wrong class donor":"unconfirmed donor identity";
      }else if(raw===1){
        if(empty(old)||oldMark===1){attendance="A";reason="source absence";value=1;}
        else{attendance="C";reason="conflicting target code";}
      }else if(raw===0){
        if(empty(old)){attendance="P";reason="source no absence";}
        else{attendance="C";reason="manual target mark contradicts source";}
      }else if(!empty(old)){
        attendance="C";reason="unverified existing target mark";
      }else if(!sourceKey){reason="unmatched student";}
      else if(!donor){reason="missing source date";}
      // Normalizing a known lesson-count code changes representation, not evidence.
      if(d.eligible===true&&attendance==="C"&&oldMark===1&&doc.targetLessonCounts===true&&Number.isInteger(digit(old))&&digit(old)>=2){
        value=1;evidence=doc.targetLessonEvidence;
      }
      if(formula&&!Object.is(old,value)){value=old;attendance="C";reason="formula would be overwritten";}
      let meal="U",mealOrigin=null;
      if(d.eligible===false){meal=fact&&fact.meal===1?"C":"X";}
      else if(d.eligible===true){
        if(fact){meal=fact.meal===1?"M":"N";mealOrigin="direct";}
        else if(doc.attendanceDrivesMeal&&attendance==="A"){meal="N";mealOrigin="attendance";}
        else if(doc.attendanceDrivesMeal&&attendance==="P"){meal="M";mealOrigin="attendance";}
        else if(attendance==="C"){meal="C";}
      }
      const day={date:d.date,eligible:d.eligible,ref:c.ref,value,formula,attendance,meal,mealOrigin,reason,evidence};
      days.push(day);byKeyDate.set(code,day);
      if(!Object.is(old,value))updates.push({key:r.key,date:d.date,ref:c.ref,before:old,after:value,evidence});
    }
    expected.push({key:r.key,name:r.name,class:r.class,studentId:r.studentId??null,sourceKey,days});
  }
  const steps=[
    {step:1,status:"checked",sourceCells:normalizedCount,sourceAbsenceCells:sourceAbsenceCount},
    {step:2,status:"checked",roster:roster.length,matched:usedSources.size,unmatched:roster.length-usedSources.size},
    {step:3,status:"planned",targetCells:targetAddresses.size,updates:updates.length}
  ];
  if(mode==="plan")return {status:"readback-required",steps,updates,expected};
  const rb=object(doc.readback,"fresh readback required");
  assert(rb.id===target.id&&nonempty(rb.readId)&&rb.readId!==target.readId,"readback target ID/fresh observation mismatch");
  const actual=array(rb.rows,"readback.rows");
  assert(actual.length===expected.length,"readback roster length mismatch");
  for(let i=0;i<expected.length;i++){
    const exp=expected[i],a=actual[i];object(a,"readback student");
    assert(a.key===exp.key&&a.name===exp.name&&a.class===exp.class&&(a.studentId??null)===exp.studentId,`readback roster/order mismatch at ${i}`);
    const cells=index(array(a.cells,"readback cells"),c=>c.date,"readback cells");
    assert(cells.size===exp.days.length,`readback grid size mismatch ${exp.key}`);
    for(const d of exp.days){const c=cells.get(d.date);assert(c&&c.ref===d.ref&&own(c,"value")&&Object.is(c.value,d.value)&&(c.formula??null)===d.formula,`readback mismatch ${exp.key}/${d.date}`);}
  }
  steps[2].status="readback-checked";
  // 4. Count each verified cell exactly once; no plan-minus-absence calculation.
  const zero=()=>({absences:0,visits:0,attendanceUnknown:0,attendanceConflicts:0,excluded:0,meals:0,nonMeals:0,mealUnknown:0,mealConflicts:0,mealExcluded:0,marksInGrid:0,unrecognizedGridCells:0,directMeals:0,attendanceBasedMeals:0});
  const add=(a,b)=>{for(const k of Object.keys(a))a[k]+=b[k];};
  const contribution=d=>{
    const v=zero(),aMap={A:"absences",P:"visits",U:"attendanceUnknown",C:"attendanceConflicts",X:"excluded"},mMap={M:"meals",N:"nonMeals",U:"mealUnknown",C:"mealConflicts",X:"mealExcluded"};
    v[aMap[d.attendance]]++;v[mMap[d.meal]]++;
    if(d.eligible===true&&!empty(d.value)){
      if(digit(d.value)===1||nmark(d.value,doc.targetNIsAbsence===true))v.marksInGrid++;else v.unrecognizedGridCells++;
    }
    if(d.meal==="M"){if(d.mealOrigin==="direct")v.directMeals++;else v.attendanceBasedMeals++;}
    return v;
  };
  const rows=[],dateTotals=new Map(),totals=zero(),issues=[],forecastCells=[],scenario=zero();
  for(const r of expected){
    const row=zero();
    for(const d of r.days){
      const c=contribution(d);add(row,c);
      if(!dateTotals.has(d.date))dateTotals.set(d.date,zero());add(dateTotals.get(d.date),c);
      let scenarioDay=d;
      const f=forecasts.get(d.date);
      if(f&&d.eligible===true&&d.attendance==="U"&&empty(d.value)&&["missing source date","unconfirmed source cell"].includes(d.reason)){
        const base=byKeyDate.get(keyDate(r.key,f.from));
        if(base&&base.eligible===true&&["A","P"].includes(base.attendance)){
          const useForecastMeal=d.meal==="U"&&doc.attendanceDrivesMeal;
          scenarioDay={...d,attendance:base.attendance,value:base.attendance==="A"?1:null,meal:useForecastMeal?(base.attendance==="A"?"N":"M"):d.meal,mealOrigin:useForecastMeal?"attendance":d.mealOrigin};
          forecastCells.push({key:r.key,date:d.date,from:f.from,attendance:base.attendance,evidence:f.evidence});
        }
      }
      add(scenario,contribution(scenarioDay));
      if(["U","C"].includes(d.attendance)||["U","C"].includes(d.meal))issues.push({key:r.key,date:d.date,attendance:d.attendance,meal:d.meal,reason:d.reason});
    }
    add(totals,row);rows.push({key:r.key,sourceKey:r.sourceKey,...row});
  }
  const byDate=[...dateTotals.entries()].map(([date,t])=>({date,...t})).sort((a,b)=>a.date.localeCompare(b.date));
  const dateCheck=zero();for(const t of dateTotals.values())add(dateCheck,t);
  assert(eq(dateCheck,totals),"row/date totals differ");
  assert(totals.absences+totals.visits+totals.attendanceUnknown+totals.attendanceConflicts+totals.excluded===targetAddresses.size,"attendance partition mismatch");
  assert(totals.meals+totals.nonMeals+totals.mealUnknown+totals.mealConflicts+totals.mealExcluded===targetAddresses.size,"meal partition mismatch");
  steps.push({step:4,status:"counted",totals});
  // 5. Reconcile only the same scope and a complete comparable meal calculation.
  let comparison={status:"no-control",cafeteria:null,difference:null,scenarioDifference:null};
  const ctl=doc.control;
  if(ctl!==undefined&&ctl!==null){
    object(ctl,"control");validateScope(ctl.scope);assert(Number.isSafeInteger(ctl.value)&&ctl.value>=0&&nonempty(ctl.evidence),"control value/evidence invalid");
    comparison.cafeteria=ctl.value;
    if(!sameScope(ctl.scope,doc.scope))comparison.status="different-scope";
    else if(totals.mealUnknown||totals.mealConflicts){
      comparison.status="partial";
      if(forecastCells.length&&scenario.mealUnknown===0&&scenario.mealConflicts===0)comparison.scenarioDifference=scenario.meals-ctl.value;
    }else{comparison.difference=totals.meals-ctl.value;comparison.status=comparison.difference===0?"matched":"difference";}
  }
  steps.push({step:5,...comparison});
  const complete=usedSources.size===roster.length&&totals.attendanceUnknown===0&&totals.attendanceConflicts===0&&totals.unrecognizedGridCells===0&&totals.mealUnknown===0&&totals.mealConflicts===0;
  const resultStatus=complete&&comparison.status==="matched"?"reconciled":!complete?"partial":comparison.status==="no-control"?"verified-no-control":comparison.status;
  const full=(count,unknown,conflict)=>unknown||conflict?null:count;
  const report={
    byStudent:rows.map(r=>({...r,fullVisits:full(r.visits,r.attendanceUnknown,r.attendanceConflicts),fullMeals:full(r.meals,r.mealUnknown,r.mealConflicts)})),
    byDate,totals:{...totals,fullVisits:full(totals.visits,totals.attendanceUnknown,totals.attendanceConflicts),fullMeals:full(totals.meals,totals.mealUnknown,totals.mealConflicts)},
    roster:roster.length,matched:usedSources.size,comparison,forecast:{cells:forecastCells,totals:scenario},resultStatus
  };
  // 6. A separate readback of the persisted result is required for completion.
  if(mode==="verify")return {status:"totals-readback-required",resultStatus,steps,report,issues};
  const rr=object(doc.reportReadback,"persisted report readback required");
  assert(nonempty(rr.readId)&&rr.readId!==target.readId&&rr.readId!==rb.readId&&nonempty(rr.ref),"report readback must be a separate observation");
  assert(eq(rr.value,report),"persisted report does not match independently counted result");
  steps.push({step:6,status:"report-readback-checked"});
  return {status:resultStatus,steps,report,issues};
}

module.exports = { auditMealJournal };
if (require.main === module) {
  try {
    const fs = require("node:fs");
    const [mode, file, ...rest] = process.argv.slice(2);
    if (!["plan", "verify", "finalize"].includes(mode) || !file || rest.length) throw new Error("Usage: node validate-journal.cjs plan|verify|finalize input.json");
    const input = JSON.parse(fs.readFileSync(file, "utf8"));
    process.stdout.write(JSON.stringify(auditMealJournal(input, mode), null, 2) + "\n");
  } catch (error) {
    process.stderr.write(JSON.stringify({status:"blocked", error:String(error.message || error)}) + "\n");
    process.exitCode = 1;
  }
}
