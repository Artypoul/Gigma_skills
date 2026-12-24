// Trusted host maps semantic headers; the model cannot supply these mappings.
// A snapshot enumerates complete selected grids, including hidden/blank rows.
const check=(x,code)=>{if(!x)throw Error(code);};
const string=x=>typeof x==='string'&&x.trim().length>0;
const normal=x=>string(x)?x.trim().normalize('NFC').toLowerCase().replace(/ё/g,'е').replace(/\s+/g,' '):'';
const iso=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x;
const unique=(xs,fn)=>new Set(xs.map(fn)).size===xs.length;
// One literal date interpretation for both source mapping and export anchors.
export function matchesDateHeader(h,date,{serial=false,date1904=false,monthAnchor=null}={}){
  if(!iso(date))return false;
  if(h===date)return true;
  if(typeof h==='string'&&h.startsWith(date+'T')&&/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,9})?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?$/.test(h)&&Number.isFinite(Date.parse(h)))return true;
  if(serial&&typeof h==='number'&&Number.isSafeInteger(h)&&h<=(date1904?2957003:2958465)&&(date1904?h>=0:h>=1&&h!==60)){
    const epoch=Date.UTC(date1904?1904:1899,date1904?0:11,date1904?1:h<60?31:30);
    if(new Date(epoch+h*86400000).toISOString().slice(0,10)===date)return true;
  }
  const n=typeof h==='number'&&Number.isSafeInteger(h)?h:typeof h==='string'&&/^\d{1,2}$/.test(h.trim())?Number(h):null;
  return monthAnchor===date.slice(0,7)&&n===Number(date.slice(8));
}
const nonblank=c=>c.formula!==null||c.formulaRange||c.mergedRange||c.type==='error'||c.value!==null&&c.value!=='';
const literal=c=>c.formula===null&&!c.formulaRange&&!c.mergedRange&&c.type!=='error';
const rowKey=(sheet,row)=>String(sheet.id)+':'+row.index;
const cellRef=(sheet,row,col)=>rowKey(sheet,row)+':'+col;
const cell=(row,col)=>row.cells[col-1];
function validateWorkbook(w){
  check(w&&string(w.fileId)&&string(w.version)&&Array.isArray(w.sheets)&&w.sheets.length>0&&unique(w.sheets,s=>s.id),'INVALID_WORKBOOK');
  let total=0;
  for(const s of w.sheets){
    check(string(s.id)&&string(s.title)&&Number.isSafeInteger(s.rowCount)&&s.rowCount>0&&s.rowCount<=10000&&Number.isSafeInteger(s.columnCount)&&s.columnCount>0&&s.columnCount<=256&&Array.isArray(s.rows)&&s.rows.length===s.rowCount,'INCOMPLETE_WORKBOOK');
    total+=s.rowCount*s.columnCount;check(total<=100000,'WORKBOOK_TOO_LARGE');
    for(let i=0;i<s.rows.length;i++){
      const r=s.rows[i];check(r.index===i+1&&typeof r.hidden==='boolean'&&Array.isArray(r.cells)&&r.cells.length===s.columnCount&&r.cells.every((c,j)=>c.column===j+1&&Object.hasOwn(c,'value')&&(c.formula===null||typeof c.formula==='string')),'INCOMPLETE_WORKBOOK');
    }
  }
}
function headerColumn(row,labels,required){
  if(labels===undefined&&!required)return null;
  check(Array.isArray(labels)&&labels.length>0&&labels.every(string),'INVALID_HEADER_MAPPING');
  const normalized=new Set(labels.map(normal));
  const cols=row.cells.filter(c=>normalized.has(normal(c.value))).map(c=>c.column);
  check(cols.length===1,'MISSING_OR_AMBIGUOUS_HEADER');
  check(literal(cell(row,cols[0])),'UNVERIFIED_HEADER');return cols[0];
}
function mapRows(workbook,config,kind){
  validateWorkbook(workbook);
  check(config&&Array.isArray(config.sheets)&&config.sheets.length===workbook.sheets.length&&unique(config.sheets,s=>s.sheetId),'INVALID_SHEET_MAPPING');
  const inventory=[],rows=[];
  for(const sheet of workbook.sheets){
    const map=config.sheets.find(s=>s.sheetId===sheet.id);
    check(map&&Array.isArray(map.blocks)&&map.blocks.length>0&&Array.isArray(map.serviceRows??[]),'INVALID_SHEET_MAPPING');
    const service=new Set(map.serviceRows??[]),blockRows=new Map();
    for(const n of service)check(Number.isSafeInteger(n)&&n>=1&&n<=sheet.rowCount,'INVALID_SERVICE_ROW');
    for(const b of map.blocks){
      check([b.header,b.first,b.last].every(Number.isSafeInteger)&&b.header>=1&&b.header<b.first&&b.first<=b.last&&b.last<=sheet.rowCount,'INVALID_BLOCK_MAPPING');
      const header=sheet.rows[b.header-1];
      const fields={name:headerColumn(header,b.nameLabels??['ФИО','Фамилия Имя Отчество'],true),class:headerColumn(header,b.classLabels,!string(b.className)),external:headerColumn(header,b.externalIdLabels,false)};
      check(unique(Object.values(fields).filter(x=>x!==null),x=>x),'OVERLAPPING_HEADER_FIELDS');
      service.add(b.header);
      let dates=[];
      if(kind==='month'){
        check(Array.isArray(b.dateHeaders)&&b.dateHeaders.length>0&&b.dateHeaders.every(x=>Number.isSafeInteger(x.column)&&x.column>=1&&x.column<=sheet.columnCount&&iso(x.date))&&unique(b.dateHeaders,x=>x.column)&&unique(b.dateHeaders,x=>x.date),'INVALID_DATE_MAPPING');
        dates=b.dateHeaders;
        for(const d of dates){
          check(!Object.values(fields).includes(d.column),'OVERLAPPING_HEADER_FIELDS');
          const headerCell=cell(header,d.column);
          check(literal(headerCell),'UNVERIFIED_HEADER');
          const h=headerCell.value;
          check(matchesDateHeader(h,d.date,{serial:b.excelSerialDates===true,date1904:sheet.date1904===true,monthAnchor:b.monthAnchor}),'DATE_HEADER_MISMATCH');
        }
        check(['complete','blankIsPresent','nIsAbsence'].every(k=>typeof b[k]==='boolean'),'MISSING_SOURCE_LEGEND');
      }
      for(let n=b.first;n<=b.last;n++){
        check(!blockRows.has(n)&&!service.has(n),'OVERLAPPING_BLOCKS');blockRows.set(n,{b,fields,dates});
      }
    }
    check([...service].every(n=>!blockRows.has(n)),'OVERLAPPING_BLOCKS');
    for(const r of sheet.rows){
      const k=rowKey(sheet,r);inventory.push(k);
      const mapped=blockRows.get(r.index),has=r.cells.some(nonblank);
      if(service.has(r.index)||!has){rows.push({rowKey:k,kind:'service'});continue;}
      // All nonblank physical rows must be classified; never silently drop a
      // second block, hidden student, or unknown lower control area.
      check(mapped,'UNCLASSIFIED_PHYSICAL_ROW');
      const {b,fields,dates}=mapped;
      // Cached formulas/errors are not reliable identity or class evidence.
      check(Object.values(fields).filter(c=>c!==null).every(c=>literal(cell(r,c))),'UNVERIFIED_IDENTITY_CELL');
      const name=cell(r,fields.name).value,cls=fields.class===null?b.className:cell(r,fields.class).value,external=fields.external===null?null:cell(r,fields.external).value;
      const raw={rowKey:k,kind:'student',name:string(name)?name:null,class:string(cls)?cls:null};
      if(external!==null&&external!==''){
        raw.externalId=String(external);raw.namespace=b.externalIdNamespace??null;
      }
      if(kind==='month')raw.days=dates.map(d=>{
        const c=cell(r,d.column);
        return {date:d.date,ref:cellRef(sheet,r,d.column),raw:typeof c.value==='number'||typeof c.value==='string'||c.value===null?c.value:String(c.value),complete:b.complete&&literal(c),blankIsPresent:b.blankIsPresent,nIsAbsence:b.nIsAbsence};
      });
      rows.push(raw);
    }
  }
  check(unique(inventory,x=>x)&&rows.length===inventory.length,'INCOMPLETE_SOURCE_INVENTORY');
  return {inventory,rows};
}
export function rosterFromWorkbook(workbook,config,scope){
  const mapped=mapRows(workbook,config,'roster');
  // The trusted mapping may include confirmed identity decisions; the store
  // still checks scope, stable IDs and membership during staging/commit.
  return {...scope,...mapped,workbook,identityDecisions:config.identityDecisions??[],membershipDecisions:config.membershipDecisions??[]};
}
export function attendanceFromWorkbook(workbook,config,roster,scope){
  const mapped=mapRows(workbook,config,'month');
  check(roster&&Array.isArray(roster.entries)&&roster.versionId===scope.rosterId,'ROSTER_SCOPE_MISMATCH');
  const identities=config.identities??[];
  check(Array.isArray(identities)&&identities.every(x=>string(x.rowKey)&&string(x.studentId)&&string(x.ref))&&unique(identities,x=>x.rowKey),'INVALID_IDENTITY_MAPPING');
  const observations=[],unmatched=[];
  const bounded=scope.start!==undefined||scope.end!==undefined;
  check(!bounded||iso(scope.start)&&iso(scope.end)&&scope.start<=scope.end,'INVALID_PERIOD');
  const classAt=(e,date)=>Array.isArray(e.memberships)?e.memberships.find(m=>m.start<=date&&m.end>=date)?.class:e.class;
  const donorRows=new Set(mapped.rows.filter(r=>r.kind==='student').map(r=>r.rowKey));
  const decisions=new Map(identities.map(x=>[x.rowKey,x])),byId=new Map(),byName=new Map(),byExternal=new Map();
  const add=(m,k,v)=>{const a=m.get(k)??[];a.push(v);m.set(k,a);};
  for(const entry of roster.entries){
    if(!entry.studentId)continue;
    add(byId,entry.studentId,entry);add(byName,normal(entry.name),entry);
    for(const e of entry.externalIds??[])add(byExternal,JSON.stringify([e.namespace,e.externalId]),entry);
  }
  check(identities.every(x=>donorRows.has(x.rowKey)&&byId.get(x.studentId)?.length===1),'INVALID_IDENTITY_MAPPING');
  const push=o=>{check(observations.length<100000,'GRID_TOO_LARGE');observations.push(o);};
  for(const r of mapped.rows){
    if(r.kind!=='student')continue;
    const decision=decisions.get(r.rowKey);
    const stable=r.externalId&&string(r.namespace)?byExternal.get(JSON.stringify([r.namespace,r.externalId]))??[]:[];
    check(stable.length<=1,'INVALID_IDENTITY_MAPPING');
    if(decision&&stable.length)check(stable[0].studentId===decision.studentId,'IDENTITY_DECISION_CONFLICT');
    const names=string(r.name)?byName.get(normal(r.name))??[]:[];
    let issue=null;
    for(const d of r.days){
      if(bounded&&(d.date<scope.start||d.date>scope.end))continue;
      const candidates=decision?byId.get(decision.studentId):r.externalId?stable:names.filter(e=>string(r.class)&&normal(classAt(e,d.date))===normal(r.class));
      if(candidates.length===1&&string(r.class)){
        push({...d,studentId:candidates[0].studentId,class:r.class});continue;
      }
      const code=candidates.length>1?'AMBIGUOUS_DONOR':'UNMATCHED_DONOR';
      if(issue===null||code==='AMBIGUOUS_DONOR')issue=code;
      // Preserve ambiguity on the actual date, even with no donor class or
      // with a wrong-class candidate alongside another matched donor.
      const possible=candidates.length?candidates:names;
      for(const e of possible){
        push({...d,studentId:e.studentId,class:string(r.class)?r.class:classAt(e,d.date)??'unresolved-class',raw:null,complete:false,identityConflict:true,originRef:d.ref,ref:JSON.stringify(['identity-candidate',d.ref,e.studentId])});
      }
    }
    if(issue)unmatched.push({rowKey:r.rowKey,code:issue});
  }
  // Source rows not in the benefit roster are retained in the trusted raw
  // snapshot, not inserted as recipients. Missing observations stay unknown.
  return {...scope,observations,workbook,physicalInventory:mapped.inventory,unmatchedSourceRows:unmatched};
}
