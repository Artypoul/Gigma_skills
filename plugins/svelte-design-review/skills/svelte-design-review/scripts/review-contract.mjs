import { readFileSync, realpathSync, lstatSync } from 'node:fs';
import { resolve, dirname, sep } from 'node:path';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';
const schema=JSON.parse(readFileSync(new URL('../references/findings-schema.json',import.meta.url),'utf8'));
const mapping=JSON.parse(readFileSync(new URL('../references/severity-mapping.json',import.meta.url),'utf8'));
const fail=m=>{throw new Error(m)};
const is=(v,t)=>t==='null'?v===null:t==='array'?Array.isArray(v):t==='object'?!!v&&typeof v==='object'&&!Array.isArray(v):t==='integer'?Number.isInteger(v):t==='number'?typeof v==='number'&&Number.isFinite(v):typeof v===t;
export function validateShape(v,s=schema,path='$'){
  const supported=['$schema','type','enum','minLength','pattern','minimum','maximum','minItems','items','properties','required','additionalProperties'];
  for(const k of Object.keys(s))if(!supported.includes(k))fail('Unsupported schema keyword '+k);
  if(s.type&&!([].concat(s.type).some(t=>is(v,t))))fail(path+': invalid type');
  if(s.enum&&!s.enum.includes(v))fail(path+': invalid enum');
  if(typeof v==='string'&&(v.length<(s.minLength??0)||s.pattern&&!new RegExp(s.pattern).test(v)))fail(path+': invalid string');
  if(typeof v==='number'&&(v<(s.minimum??-Infinity)||v>(s.maximum??Infinity)))fail(path+': invalid number');
  if(Array.isArray(v)){
    if(v.length<(s.minItems??0))fail(path+': missing items');
    if(s.items)v.forEach((x,i)=>validateShape(x,s.items,path+'.'+i));
  }else if(v&&typeof v==='object'){
    for(const k of s.required??[])if(!Object.hasOwn(v,k))fail(path+': missing '+k);
    if(s.properties)for(const k of Object.keys(v)){
      if(!Object.hasOwn(s.properties,k)){if(s.additionalProperties===false)fail(path+': unexpected '+k);continue}
      validateShape(v[k],s.properties[k],path+'.'+k);
    }
  }return v;
}
export function mapImpact(impact){if(!Object.hasOwn(mapping.impact,impact))fail('Unknown impact');return mapping.impact[impact]}
export function normalizeObservation(source,impact,rationale){
  validateShape(source,schema.properties.findings.items.properties.observations.items);
  if(typeof rationale!=='string'||!rationale.trim())fail('Impact rationale required');
  return {observation:structuredClone(source),severity:mapImpact(impact),rationale};
}
const unique=(arr,k)=>{const m=new Map();for(const x of arr){if(m.has(x[k]))fail('Duplicate '+k);m.set(x[k],x)}return m};
const union=(a,b)=>[...new Set([...a,...b])];
const canonical=v=>v===undefined?'undefined':v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const same=(a,b)=>canonical(a)===canonical(b);
export function routeSpecialists({visual=false,technical=false,visited=[]}={}){
  return {owner:visual?'design':technical?'deep':null,next:(visual?technical?['design','deep']:['design']:technical?['deep']:[]).filter(s=>!visited.includes(s)),shared:true};
}
export function mergeFindings(a,b){
  if(a.confidence!=='confirmed'||b.confidence!=='confirmed'||a.disposition!=='defect'||b.disposition!=='defect'||
    !same(a.root_cause,b.root_cause)||['owner','severity','status','impact','expected','actual','minimal_fix'].some(k=>a[k]!==b[k])||!same(a.exception,b.exception))fail('No compatible confirmed cause; reconcile manually');
  return {finding:{...structuredClone(a),domain:a.domain===b.domain?a.domain:'cross',
    observations:[...structuredClone(a.observations),...structuredClone(b.observations)],evidence_ids:union(a.evidence_ids,b.evidence_ids),
    affected_cases:union(a.affected_cases,b.affected_cases),regression_cases:union(a.regression_cases,b.regression_cases),verification:[...a.verification,...b.verification]},
    decision:'merge '+b.finding_id+' into '+a.finding_id+' for '+a.root_cause.key};
}
export function evaluate(s){
  validateShape(s);
  const evidence=unique(s.evidence,'evidence_id'),cases=unique(s.matrix,'case_id'),dims=unique(s.dimensions,'name');unique(s.findings,'finding_id');
  const get=refs=>refs.map(id=>evidence.get(id)??fail('Unknown evidence ID '+id));
  const fresh=e=>e.revision===s.revision&&e.result==='PASS';
  const safeRoute=v=>!/[?#]/.test(v)&&!(/^[a-z]+:\/\/[^/]*@/i.test(v));
  for(const e of s.evidence){
    if(!cases.has(e.case_id)||!same(e.condition,cases.get(e.case_id).condition))fail('Evidence condition mismatch');
    if(!safeRoute(e.condition.route)||!safeArtifact(e.artifact))fail('Unsafe evidence metadata');
    if(e.method==='browser'?!['geometry','screenshot','critique','interaction','accessibility'].includes(e.kind):e.kind!==e.method)fail('Evidence method/kind mismatch');
  }
  for(const c of s.matrix){get(c.evidence_ids);if(!safeRoute(c.condition.route))fail('Unsafe matrix route')}
  const casePass=c=>!c.stale&&c.status==='PASS'&&get(c.evidence_ids).some(e=>fresh(e)&&e.case_id===c.case_id&&e.method==='browser');
  let points=0,evaluated=0,applicable=0;
  for(const [name,weight] of Object.entries(mapping.weights)){
    const d=dims.get(name)??fail('Missing dimension '+name),refs=get(d.evidence_ids);
    const relevant=s.matrix.filter(c=>c.dimensions.includes(name)&&c.status!=='NOT_APPLICABLE');
    if(d.status==='NOT_APPLICABLE'){if(relevant.length||d.grade!==null)fail('N/A cannot hide applicable cases');continue}
    applicable+=weight;
    if(d.status==='PASS'&&d.grade!==null&&relevant.length&&relevant.every(c=>casePass(c)&&mapping.dimension_evidence[name].every(kind=>refs.some(e=>fresh(e)&&e.case_id===c.case_id&&e.method==='browser'&&e.kind===kind)))){points+=weight*d.grade/4;evaluated+=weight}
    else if(d.grade!==null)fail('Grade without complete applicable evidence');
  }
  const resolved=f=>{
    if(f.status==='accepted')return !!f.exception&&!(f.severity==='P0'&&f.domain!=='visual');
    if(f.status!=='verified')return false;
    const history=f.verification.filter(v=>v.revision===s.revision);
    if(history.some(v=>['introduced','persistent','stale','out_of_scope','reproduced'].includes(v.outcome)))return false;
    const refs=history.filter(v=>v.outcome==='not_reproduced').flatMap(v=>get(v.evidence_ids)).filter(fresh);
    const affected=union(f.affected_cases,f.regression_cases);
    return affected.length>0&&affected.every(id=>{
      const current=refs.filter(e=>e.case_id===id);
      const visual=current.some(e=>e.method==='browser'&&['geometry','screenshot','interaction','accessibility'].includes(e.kind));
      const technical=current.some(e=>e.method==='test');
      return f.domain==='visual'?visual:f.domain==='technical'?technical:visual&&technical;
    });
  };
  for(const f of s.findings){
    if(f.severity!==mapImpact(f.impact))fail('Impact priority mismatch');
    if(f.status==='accepted'&&!f.exception)fail('Missing exception');
    const refs=get(f.evidence_ids);
    for(const c of [...f.affected_cases,...f.regression_cases])if(!cases.has(c))fail('Unknown affected case');
    for(const v of f.verification)get(v.evidence_ids);
    if(f.confidence==='confirmed'&&f.disposition==='defect'&&(!f.affected_cases.length||!refs.length||f.domain==='visual'&&!refs.some(e=>e.method==='browser'&&f.affected_cases.includes(e.case_id))))fail('Confirmed defect needs evidence');
    if(f.status==='verified'&&!resolved(f))fail('Unverified fix marked verified');
  }
  const defects=s.findings.filter(f=>f.confidence==='confirmed'&&f.disposition==='defect');
  const severe=defects.filter(f=>['P0','P1'].includes(f.severity)&&!resolved(f));
  const introduced=defects.filter(f=>!resolved(f)&&f.verification.some(v=>v.revision===s.revision&&v.outcome==='introduced'));
  const complete=applicable>0&&evaluated===applicable&&s.matrix.every(c=>c.status==='NOT_APPLICABLE'||casePass(c));
  const score=complete?100*points/applicable:null;
  const gaps=s.findings.some(f=>f.disposition==='contract_gap'&&f.status!=='accepted');
  const gates={visual:severe.some(f=>f.domain!=='technical')||introduced.some(f=>f.domain!=='technical')||gaps?'FAIL':!complete?'INCOMPLETE':score<mapping.minimum_score?'FAIL':'PASS'};
  for(const [k,g] of Object.entries(s.gates)){
    const refs=get(g.evidence_ids),method={provenance:'provenance',technical:'test',review:'review'}[k];
    gates[k]=g.status==='PASS'&&!refs.some(e=>fresh(e)&&e.method===method)?'INCOMPLETE':g.status;
  }
  const required=unique(s.gates.technical.checks,'check_id');
  for(const c of required.values()){
    const refs=get(c.evidence_ids);
    if(c.status==='FAIL')gates.technical='FAIL';
    else if(c.status!=='NOT_APPLICABLE'&&(c.status!=='PASS'||!refs.some(e=>fresh(e)&&e.method==='test'))&&gates.technical==='PASS')gates.technical='INCOMPLETE';
  }
  if(severe.some(f=>f.domain!=='visual')||introduced.some(f=>f.domain!=='visual'))gates.technical='FAIL';
  if(s.gates.review.review_kind==='not-run'&&gates.review==='PASS'||s.gates.review.independent_required&&s.gates.review.review_kind!=='independent'&&gates.review==='PASS')gates.review='BLOCKED';
  return {points,evaluated_weight:evaluated,applicable_weight:applicable,score,complete,gates,metadata_ready:Object.values(gates).every(v=>v==='PASS'),unresolved:defects.filter(f=>!resolved(f)).map(f=>f.finding_id)};
}
function safeArtifact(path){
  return /^[A-Za-z0-9][A-Za-z0-9_.\/-]*$/.test(path)&&!path.split('/').some(x=>!x||x==='.'||x==='..');
}
export function verifyArtifacts(s,root){
  validateShape(s);
  const base=resolve(root);
  if(realpathSync(base)!==base||!lstatSync(base).isDirectory())fail('Artifact root must be a real trusted directory');
  for(const e of s.evidence){
    if(!safeArtifact(e.artifact))fail('Unsafe artifact path');
    const path=resolve(base,e.artifact);
    if(!path.startsWith(base+sep)||realpathSync(path)!==path||!lstatSync(path).isFile())fail('Unsafe or absent artifact');
    const actual=createHash('sha256').update(readFileSync(path)).digest('hex');
    if(actual!==e.sha256)fail('Artifact hash mismatch');
  }
  return true;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  try{const path=resolve(process.argv[2]);const session=JSON.parse(readFileSync(path,'utf8'));const result=evaluate(session);verifyArtifacts(session,process.argv[3]??dirname(path));const ready=result.metadata_ready;console.log(JSON.stringify({...result,artifacts_verified:true,ready},null,2));process.exitCode=ready?0:2}
  catch{console.error('Invalid review contract; inspect local redacted input.');process.exitCode=1}
}
