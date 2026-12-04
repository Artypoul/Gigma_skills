// Conservative structure proposal, not authority to mark a pupil present.
// Do not use filenames, formula caches or guessed month/year.
const norm=x=>typeof x==='string'?x.trim().normalize('NFC').toLowerCase().replace(/ё/g,'е').replace(/\s+/g,' '):'';
export const classKey=norm; // same normalization as existing roster/store
const classValue=x=>typeof x==='string'&&/^\d{1,2}\s*[- ]?\s*[\p{L}]{1,3}$/u.test(x.trim());
const literal=c=>c&&c.formula===null&&!c.formulaRange&&!c.mergedRange&&c.type!=='error';
const has=c=>!literal(c)||c.value!==null&&c.value!=='';
const labels={name:['ФИО','Фамилия Имя Отчество','Ф.И.О.'],class:['Класс'],id:['ID','Идентификатор']};
const columns=(r,ls)=>r.cells.filter(c=>literal(c)&&ls.some(l=>norm(l)===norm(c.value))).map(c=>c.column);
const at=(r,col)=>r?.cells[col-1];
function iso(x){
 if(typeof x!=='string')return null;
 const m=x.match(/^(\d{4}-\d{2}-\d{2})(?:T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,9})?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?)?$/);
 if(!m||!Number.isFinite(Date.parse(x)))return null;
 return new Date(m[1]).toISOString().slice(0,10)===m[1]?m[1]:null;
}
function heading(row){
 if(!row)return null;
 const nonempty=row.cells.filter(has);
 if(nonempty.length!==1||!literal(nonempty[0])||typeof nonempty[0].value!=='string')return null;
 const m=nonempty[0].value.trim().match(/^класс\s*[:\-]?\s*(.+)$/iu);
 return m&&classValue(m[1])?m[1].trim():null;
}
export function profileWorkbook(workbook){
 const issues=[],sheets=[],kinds=new Set();
 const issue=(sheetId,row,code)=>{if(issues.length<256)issues.push({sheetId,row,code});else if(issues.length===256)issues.push({code:'PROFILE_ISSUE_LIMIT'});};
 for(const s of workbook.sheets){
   if(typeof s.id!=='string'||!/^\d{1,10}$/.test(s.id)){issue(null,0,'INVALID_SHEET_ID');continue;}
   const headers=[],serviceRows=new Set(),blocks=[];
   for(const r of s.rows){
     const n=columns(r,labels.name);
     if(!n.length)continue;
     const c=columns(r,labels.class),id=columns(r,labels.id);
     if(n.length!==1||c.length>1||id.length>1){issue(s.id,r.index,'AMBIGUOUS_HEADER');continue;}
     const cls=c.length?null:heading(s.rows[r.index-2]);
     const dateHeaders=r.cells.filter(literal).map(c=>({column:c.column,date:iso(c.value)})).filter(d=>d.date);
     if(new Set(dateHeaders.map(d=>d.date)).size!==dateHeaders.length){issue(s.id,r.index,'DUPLICATE_DATE_HEADER');continue;}
     if(!c.length&&!cls){issue(s.id,r.index,'CLASS_HEADER_MISSING');continue;}
     if(headers.length>=256){issue(s.id,r.index,'PROFILE_HEADER_LIMIT');break;}
     headers.push({row:r.index,name:n[0],classCol:c[0]??null,className:cls,id:id[0]??null,dateHeaders});
     serviceRows.add(r.index);
     if(cls)serviceRows.add(r.index-1);
   }
   for(let i=0;i<headers.length;i++){
     const h=headers[i],end=i+1<headers.length?headers[i+1].row-(headers[i+1].className?2:1):s.rowCount;
     const pupils=[],classes=new Set();
     for(let r=h.row+1;r<=end;r++){
       if(serviceRows.has(r))continue;
       const row=s.rows[r-1];
       if(!row.cells.some(has))continue;
       const n=at(row,h.name),c=h.classCol?at(row,h.classCol):null;
       if(literal(n)&&typeof n.value==='string'&&/^(итого|всего|total)$/iu.test(n.value.trim())&&(!c||literal(c)&&!c.value)){
         serviceRows.add(r);continue;
       }
       if(!literal(n)||typeof n.value!=='string'||!n.value.trim()||h.classCol&&(!literal(c)||!classValue(c.value))||h.id&&!literal(at(row,h.id))){
         issue(s.id,r,'UNCLASSIFIED_PHYSICAL_ROW');continue;
       }
       pupils.push(r);classes.add(h.classCol?c.value.trim():h.className);
     }
     if(!pupils.length){issue(s.id,h.row,'EMPTY_BLOCK');continue;}
     // Split only at explicitly recognized service rows; blank rows are
     // inventoried by the original mapper. Never suppress unknown nonblank rows.
     let first=pupils[0],last=first;
     const add=()=>{if(blocks.length>=512){issue(s.id,h.row,'PROFILE_BLOCK_LIMIT');return;}blocks.push({header:h.row,first,last,
       nameLabels:labels.name,...(h.classCol?{classLabels:labels.class}:{className:h.className}),
       ...(h.id?{externalIdLabels:labels.id}:{}),dateHeaders:h.dateHeaders,
       classes:[...classes].sort(),kind:h.dateHeaders.length?'attendance':'roster-candidate'});};
     for(const r of pupils.slice(1)){
       if([...serviceRows].some(v=>v>last&&v<r)){add();first=r;}
       last=r;
     }
     add();kinds.add(h.dateHeaders.length?'attendance':'roster-candidate');
   }
   for(const r of s.rows)if(r.cells.some(has)&&!serviceRows.has(r.index)&&!blocks.some(b=>r.index>=b.first&&r.index<=b.last))issue(s.id,r.index,'UNCLASSIFIED_PHYSICAL_ROW');
   if(!blocks.length)issue(s.id,0,'UNRECOGNIZED_SHEET');
   sheets.push({sheetId:s.id,hidden:s.hidden===true,serviceRows:[...serviceRows].sort((a,b)=>a-b),blocks});
 }
 const kind=issues.length||kinds.size!==1?'unknown':[...kinds][0];
 return {kind,sheets,issues};
}
export function proposedMapping(profile,legend){
 if(profile.kind!=='attendance'||!legend||!['complete','blankIsPresent','nIsAbsence'].every(k=>typeof legend[k]==='boolean'))throw Error('MISSING_SOURCE_LEGEND');
 return {sheets:profile.sheets.map(s=>({sheetId:s.sheetId,serviceRows:s.serviceRows,blocks:s.blocks.map(({classes,kind,...b})=>{
   if(b.externalIdLabels&&(typeof legend.externalIdNamespace!=='string'||!legend.externalIdNamespace.trim()||legend.externalIdNamespace.length>512))throw Error('MISSING_ID_NAMESPACE');
   return {...b,...(b.externalIdLabels?{externalIdNamespace:legend.externalIdNamespace}:{}),complete:legend.complete,blankIsPresent:legend.blankIsPresent,nIsAbsence:legend.nIsAbsence};
 })}))};
}

export function proposedRosterMapping(profile,namespace){
 if(profile.kind!=='roster-candidate')throw Error('ROSTER_PROFILE_REQUIRED');
 return {sheets:profile.sheets.map(s=>({sheetId:s.sheetId,serviceRows:s.serviceRows,blocks:s.blocks.map(({classes,kind,dateHeaders,...b})=>{
   if(b.externalIdLabels&&(typeof namespace!=='string'||!namespace.trim()||namespace.length>512))throw Error('MISSING_ID_NAMESPACE');
   return {...b,...(b.externalIdLabels?{externalIdNamespace:namespace}:{})};
 })}))};
}
