import { createHash } from 'node:crypto';
import { lstatSync, realpathSync, opendirSync } from 'node:fs';
import { resolve, relative, isAbsolute, join, extname, sep } from 'node:path';
import { XlsxReader, localPathIdentity, digestLocalFile } from './xlsx.mjs';
import { profileWorkbook, proposedMapping, proposedRosterMapping } from './workbook-discovery.mjs';
import { requiredCoverage, coverageFor } from './source-selection.mjs';
import { transaction } from '../db/sqlite.mjs';
const check=(x,c)=>{if(!x)throw Error(c);};
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const valid=x=>typeof x==='string'&&x.trim().length>0&&x.length<=512;
const pathKey=p=>process.platform==='win32'?p.toLowerCase():p;
const contains=(root,p)=>{const r=relative(root,p);return r===''||(!isAbsolute(r)&&r!=='..'&&!r.startsWith('..'+sep));};
const canonical=p=>{check(isAbsolute(p)&&!/^\\\\/.test(p),'INVALID_FOLDER_PATH');const c=realpathSync(p);check(pathKey(c)===pathKey(resolve(p)),'FOLDER_ALIAS_FORBIDDEN');return c;};
const plain=(p,dir=false)=>{const st=lstatSync(p);check(!st.isSymbolicLink()&&(dir?st.isDirectory():st.isFile()&&st.nlink===1),'FOLDER_ALIAS_FORBIDDEN');return st;};
const safePath=(root,p,dir=false)=>{
 check(contains(root,p),'FOLDER_PATH_OUTSIDE_ROOT');
 const r=relative(root,p);let parent=root;plain(parent,true);check(pathKey(canonical(parent))===pathKey(root),'FOLDER_PATH_CHANGED');
 for(const part of r.split(sep).filter(Boolean)){parent=join(parent,part);plain(parent,parent!==p||dir);}
 check(pathKey(canonical(p))===pathKey(p),'FOLDER_PATH_CHANGED');
 return plain(p,dir);
};
const page=(rows,offset=0,limit=25)=>{check(Number.isSafeInteger(offset)&&offset>=0&&Number.isSafeInteger(limit)&&limit>=1&&limit<=100,'INVALID_PAGE');return {total:rows.length,rows:rows.slice(offset,offset+limit),nextOffset:offset+limit<rows.length?offset+limit:null};};
export function prepareFolderRoots(config){
 const x=config.xlsx;if(!x?.sourceFolders)return [];
 check(Array.isArray(x.sourceFolders)&&x.sourceFolders.length<=16,'INVALID_FOLDER_CONFIG');
 const excluded=[config.database,...(x.copies??[]).map(f=>f.path),...(config.backupDirectory?[config.backupDirectory]:[])].map(p=>resolve(p));
 const roots=x.sourceFolders.map(r=>{
   check(r&&valid(r.id)&&valid(r.label)&&isAbsolute(r.path)&&(r.recursive===undefined||typeof r.recursive==='boolean'),'INVALID_FOLDER_CONFIG');
   const path=canonical(r.path);plain(path,true);
   check(!excluded.some(p=>contains(path,p)),'FOLDER_OUTPUT_CONFLICT');
   return {id:r.id,label:r.label,path,rootHash:localPathIdentity(path),recursive:r.recursive!==false};
 });
 check(new Set(roots.map(r=>r.id)).size===roots.length&&roots.every((a,i)=>roots.every((b,j)=>i===j||!contains(a.path,b.path))),'OVERLAPPING_SOURCE_FOLDERS');
 return roots;
}
export class FolderCatalog{
 #db;#school;#actor;#store;#roots;#python;
 constructor(db,principal,store,roots,python){this.#db=db;this.#school=principal.school;this.#actor=principal.actor;this.#store=store;this.#roots=new Map(roots.map(r=>[r.id,r]));this.#python=python;}
 #role(operator=false){
   const roles=this.#db.prepare('SELECT role FROM roles WHERE school_id=? AND actor_id=?').all(this.#school,this.#actor);
   check(roles.some(r=>operator?r.role==='operator':['operator','approver','reader'].includes(r.role)),'ACCESS_DENIED');
 }
 #root(id){const r=this.#roots.get(id);check(r,'ACCESS_DENIED');return r;}
 list(offset,limit){this.#role();return page([...this.#roots.values()].map(({id,label,recursive})=>({rootId:id,label,recursive})),offset,limit);}
 #scan(root){
   const entries=[],issues=[],started=Date.now();let complete=true,visited=0,bytes=0,manifestBytes=0;
   const append=e=>{manifestBytes+=Buffer.byteLength(JSON.stringify(e));check(manifestBytes<=8*1024*1024,'SCAN_MANIFEST_TOO_LARGE');entries.push(e);};
   const bad=(code,path)=>{complete=false;issues.push({code,relativePath:path});};
   const walk=(dir,depth)=>{
     if(Date.now()-started>60000||visited>=512){bad('SCAN_LIMIT',relative(root.path,dir));return;}
     if(depth>12){bad('SCAN_DEPTH_LIMIT',relative(root.path,dir));return;}
     let handle,names=[];
     try{
       safePath(root.path,dir,true);handle=opendirSync(dir);
       for(let d;(d=handle.readSync())!==null;){
         if(++visited>512){bad('SCAN_ENTRY_LIMIT',relative(root.path,dir));break;}
         names.push(d.name);
       }
     }catch{bad('DIRECTORY_UNREADABLE',relative(root.path,dir));}
     finally{if(handle)try{handle.closeSync();}catch{}}
     names.sort();
     for(const name of names){
       if(Date.now()-started>60000){bad('SCAN_TIME_LIMIT',relative(root.path,dir));break;}
       const path=join(dir,name),rel=relative(root.path,path);
       if(name.startsWith('.')||name.startsWith('~$')){append({relativePath:rel,status:'skipped',code:'SERVICE_FILE'});continue;}
       let st;
       try{st=lstatSync(path);check(!st.isSymbolicLink(),'FOLDER_ALIAS_FORBIDDEN');}catch{bad('UNSAFE_OR_UNREADABLE_ENTRY',rel);continue;}
       if(st.isDirectory()){if(root.recursive)walk(path,depth+1);else append({relativePath:rel,status:'skipped',code:'NONRECURSIVE_DIRECTORY'});continue;}
       if(!st.isFile()||st.nlink!==1){bad('UNSAFE_OR_UNREADABLE_ENTRY',rel);continue;}
       const ext=extname(name).toLowerCase();
       if(ext!=='.xlsx'){
         const excel=['.xls','.xlsm','.xlsb'].includes(ext);let item={relativePath:rel,status:excel?'unsupported':'skipped',code:excel?'UNSUPPORTED_EXCEL_FORMAT':'OTHER_FILE',size:st.size};
         if(excel){
           bytes+=st.size;
           if(st.size>16*1024*1024||bytes>64*1024*1024)bad('SCAN_BYTE_LIMIT',rel);
           else try{safePath(root.path,path);item.version=digestLocalFile(path,this.#python);safePath(root.path,path);}catch{bad('UNREADABLE_EXCEL_DIGEST',rel);}
         }
         append(item);continue;
       }
       let entry={relativePath:rel,size:st.size,status:'blocked',code:'XLSX_READ_FAILED'};
       try{
         safePath(root.path,path);const pathHash=localPathIdentity(path);
         const binding=this.#db.prepare('SELECT * FROM xlsx_file_bindings WHERE path_hash=?').get(pathHash);
         if(binding?.kind==='copy'){append({...entry,status:'skipped',code:'REGISTERED_COPY'});continue;}
         const fileId=binding?.file_id??'folder-'+pathHash;
         entry={...entry,pathHash,fileId};
         bytes+=st.size;
         if(st.size>16*1024*1024||bytes>64*1024*1024){bad('SCAN_BYTE_LIMIT',rel);append({...entry,code:'SCAN_BYTE_LIMIT'});continue;}
         const reader=new XlsxReader({syntheticOnly:true,allowedFiles:[{id:fileId,path}],pythonExecutable:this.#python});
         const workbook=reader.read(fileId);safePath(root.path,path);
         const profile=profileWorkbook(workbook);check(Buffer.byteLength(JSON.stringify(profile))<=256*1024,'PROFILE_TOO_LARGE');
         entry={...entry,version:workbook.version,profile,status:'profiled',code:null};
       }catch{
         // A parse error is reviewable only when the exact original bytes are
         // bound to the exclusion. An unreadable digest makes the scan incomplete.
         try{safePath(root.path,path);entry.version=digestLocalFile(path,this.#python);safePath(root.path,path);}catch{bad('UNREADABLE_EXCEL_DIGEST',rel);}
       }
       append(entry);
     }
   };
   walk(root.path,0);
   entries.sort((a,b)=>a.relativePath<b.relativePath?-1:a.relativePath>b.relativePath?1:0);
   issues.sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)));
   const manifest={policyVersion:1,rootHash:root.rootHash,recursive:root.recursive,complete,entries,issues};
   check(Buffer.byteLength(JSON.stringify(manifest))<=8*1024*1024,'SCAN_MANIFEST_TOO_LARGE');
   return manifest;
 }
 #binding(entry){
   if(!entry.pathHash||!entry.fileId)return;
   const old=this.#db.prepare('SELECT * FROM xlsx_file_bindings WHERE file_id=? OR path_hash=?').all(entry.fileId,entry.pathHash);
   check(!old.length||old.length===1&&old[0].file_id===entry.fileId&&old[0].path_hash===entry.pathHash&&old[0].kind==='source','XLSX_BINDING_CONFLICT');
   check(!this.#db.prepare("SELECT 1 FROM export_targets WHERE provider='xlsx' AND file_id=?").get(entry.fileId),'XLSX_BINDING_CONFLICT');
   if(!old.length)this.#db.prepare('INSERT INTO xlsx_file_bindings VALUES(?,?,?)').run(entry.fileId,entry.pathHash,'source');
 }
 scan(rootId){
   this.#role();const root=this.#root(rootId),manifest=this.#scan(root);
   const manifestHash=hash(manifest),scanId=hash([this.#school,this.#actor,root.id,manifestHash]);
   transaction(this.#db,()=>{
     // Binding is a fail-closed technical write; approved records are untouched.
     for(const entry of manifest.entries)this.#binding(entry);
     this.#db.prepare('INSERT OR IGNORE INTO folder_scans VALUES(?,?,?,?,?,?,?)').run(this.#school,this.#actor,scanId,root.id,root.rootHash,manifestHash,JSON.stringify(manifest));
   });
   const counts={profiled:0,blocked:0,unsupported:0,skipped:0};
   for(const e of manifest.entries)counts[e.status]++;
   return {scanId,manifestHash,complete:manifest.complete,counts,issueCodes:[...new Set(manifest.issues.map(i=>i.code))]};
 }
 #getScan(scanId){
   this.#role();const row=this.#db.prepare('SELECT * FROM folder_scans WHERE school_id=? AND actor_id=? AND id=?').get(this.#school,this.#actor,scanId);
   check(row,'ACCESS_DENIED');const root=this.#root(row.root_id);check(root.rootHash===row.root_hash,'STALE_SELECTION');return {row,root,manifest:JSON.parse(row.payload)};
 }
 #public(e){return {fileId:e.fileId??null,status:e.status,code:e.code??null,version:e.version??null,profile:e.profile??null};}
 scanPage(scanId,offset,limit){const {manifest}=this.#getScan(scanId);return {scanId,complete:manifest.complete,...page(manifest.entries.map(e=>this.#public(e)),offset,limit)};}
 rosterCandidates(scanId,offset,limit){const {manifest}=this.#getScan(scanId);return {scanId,complete:manifest.complete,...page(manifest.entries.filter(e=>e.profile?.kind==='roster-candidate').map(e=>this.#public(e)),offset,limit)};}
 #requirements(rosterId,start,end){
   this.#role(true);const roster=this.#store.readRosterForImport(rosterId);
   const scope=this.#db.prepare('SELECT start,end FROM rosters WHERE school_id=? AND id=?').get(this.#school,rosterId);
   check(scope&&start>=scope.start&&end<=scope.end,'PERIOD_OUTSIDE_ROSTER');
   return requiredCoverage(roster,start,end);
 }
 select(scanId,rosterId,start,end){
   const {row,manifest}=this.#getScan(scanId),requirements=this.#requirements(rosterId,start,end);
   const coverage=coverageFor(manifest.entries,requirements);
   const unresolved=manifest.entries.filter(e=>e.status==='blocked'||e.status==='unsupported'||e.profile?.kind==='unknown'||e.profile?.kind==='roster-candidate').map(e=>({fileId:e.fileId??null,ref:hash(e.relativePath),code:e.profile?.kind==='roster-candidate'?'ROLE_REVIEW_REQUIRED':e.code??'PROFILE_REVIEW_REQUIRED'}));
   const payload={scanId,rosterId,start,end,requirements,coverage,unresolved,manifestHash:row.manifest_hash};
   const selectionHash=hash(payload),selectionId=hash([this.#school,this.#actor,selectionHash]);
   check(Buffer.byteLength(JSON.stringify(payload))<=8*1024*1024,'SELECTION_TOO_LARGE');
   transaction(this.#db,()=>this.#db.prepare('INSERT OR IGNORE INTO folder_selections VALUES(?,?,?,?,?,?,?)').run(this.#school,this.#actor,selectionId,scanId,rosterId,selectionHash,JSON.stringify(payload)));
   return {selectionId,selectionHash,complete:manifest.complete,ready:manifest.complete&&!unresolved.length&&!coverage.counts.missing&&!coverage.counts.conflict&&!requirements.unassigned&&coverage.fileIds.length>0,counts:coverage.counts,candidateCount:coverage.fileIds.length,unresolvedCount:unresolved.length};
 }
 #getSelection(id){
   this.#role(true);const row=this.#db.prepare('SELECT * FROM folder_selections WHERE school_id=? AND actor_id=? AND id=?').get(this.#school,this.#actor,id);
   check(row,'ACCESS_DENIED');const scan=this.#getScan(row.scan_id),payload=JSON.parse(row.payload);
   this.#requirements(payload.rosterId,payload.start,payload.end);
   return {row,payload,...scan,selectionRow:row};
 }
 selectionPage(id,offset,limit){
   const {payload,manifest}=this.#getSelection(id),ids=new Set(payload.coverage.fileIds);
   const rows=manifest.entries.filter(e=>ids.has(e.fileId)||payload.unresolved.some(u=>u.ref===hash(e.relativePath))).map(e=>({...this.#public(e),ref:hash(e.relativePath),candidate:ids.has(e.fileId)}));
   return {selectionId:id,selectionHash:hash(payload),...page(rows,offset,limit)};
 }
 coveragePage(id,offset,limit){const {payload}=this.#getSelection(id);return {selectionId:id,counts:payload.coverage.counts,...page(payload.coverage.rows,offset,limit)};}
 // Local admin only: contains relative filenames, never exported as MCP output.
 reviewScan(id){const {row,manifest}=this.#getScan(id);return {scanId:id,manifestHash:row.manifest_hash,manifest};}
 prepareRosterRegistration(input){
   this.#role(true);const {row,manifest,root}=this.#getScan(input.scanId);
   check(input.manifestHash===row.manifest_hash,'PLAN_HASH_MISMATCH');check(manifest.complete,'SCAN_INCOMPLETE');check(valid(input.reviewRef),'TRUSTED_REVIEW_REQUIRED');
   const e=manifest.entries.find(e=>e.fileId===input.fileId&&e.profile?.kind==='roster-candidate');check(e,'ROSTER_PROFILE_REQUIRED');
   const fresh=()=>check(hash(this.#scan(root))===row.manifest_hash,'STALE_SELECTION');fresh();
   const path=join(root.path,e.relativePath);safePath(root.path,path);
   const workbook=new XlsxReader({syntheticOnly:true,allowedFiles:[{id:e.fileId,path}],pythonExecutable:this.#python}).read(e.fileId);
   safePath(root.path,path);check(workbook.version===e.version,'STALE_SELECTION');fresh();
   const mapping=input.mapping??proposedRosterMapping(e.profile,input.externalIdNamespace);
   transaction(this.#db,()=>this.#binding(e));
   return {reader:{read:id=>{check(id===e.fileId,'ACCESS_DENIED');return workbook;}},fileId:e.fileId,mapping,mappingVersion:hash(mapping),scope:{...input.scope,folderRosterSelection:{scanId:input.scanId,manifestHash:input.manifestHash,reviewRef:input.reviewRef}},actors:input.actors};
 }
 review(id){const {payload,manifest}=this.#getSelection(id);return {selectionId:id,selectionHash:hash(payload),payload,manifest};}
 prepareRegistration(input){
   const {selectionRow,payload,manifest,root}=this.#getSelection(input.selectionId);
   check(input.selectionHash===selectionRow.selection_hash,'PLAN_HASH_MISMATCH');
   check(manifest.complete,'SCAN_INCOMPLETE');check(valid(input.reviewRef),'TRUSTED_REVIEW_REQUIRED');
   check(input.scope?.rosterId===payload.rosterId&&input.scope.start===payload.start&&input.scope.end===payload.end,'INVALID_SCOPE');
   const assertFresh=()=>{
     check(hash(this.#scan(root))===payload.manifestHash,'STALE_SELECTION');
     check(hash(this.#requirements(payload.rosterId,payload.start,payload.end))===hash(payload.requirements),'STALE_SELECTION');
   };
   assertFresh();
   const ids=input.fileIds??payload.coverage.fileIds;
   check(Array.isArray(ids)&&ids.length>0&&ids.length<=128&&new Set(ids).size===ids.length&&ids.every(id=>payload.coverage.fileIds.includes(id)),'INVALID_BATCH_FILES');
   const exclusions=input.excludedRefs??[];
   check(Array.isArray(exclusions)&&new Set(exclusions).size===exclusions.length&&exclusions.length===payload.unresolved.length&&payload.unresolved.every(u=>exclusions.includes(u.ref)),'TRUSTED_EXCLUSION_REQUIRED');
   const coverage=coverageFor(manifest.entries,payload.requirements,new Set(ids));
   check(!coverage.counts.conflict,'SELECTION_CONFLICT');
   check(!coverage.counts.missing&&!coverage.counts.unassignedPupilDays||input.allowPartial===true,'SELECTION_INCOMPLETE');
   const selected=manifest.entries.filter(e=>ids.includes(e.fileId));
   const captured=new Map(),files=[];let captureBytes=0;
   const fileLegends=input.fileLegends??[];
   check(Array.isArray(fileLegends)&&new Set(fileLegends.map(x=>x?.fileId)).size===fileLegends.length&&fileLegends.every(x=>x&&ids.includes(x.fileId)&&x.legend),'INVALID_SOURCE_LEGEND');
   const legends=new Map(fileLegends.map(x=>[x.fileId,x.legend]));
   for(const e of selected){
     const path=join(root.path,e.relativePath);safePath(root.path,path);
     const reader=new XlsxReader({syntheticOnly:true,allowedFiles:[{id:e.fileId,path}],pythonExecutable:this.#python});
     const workbook=reader.read(e.fileId);safePath(root.path,path);
     check(workbook.version===e.version,'STALE_SELECTION');
     const mapping=proposedMapping(e.profile,legends.get(e.fileId)??input.legend);
     captureBytes+=Buffer.byteLength(JSON.stringify(workbook));check(captureBytes<=8*1024*1024,'SOURCE_TOO_LARGE');
     captured.set(e.fileId,workbook);
     files.push({fileId:e.fileId,mappingVersion:hash(mapping),mapping});
   }
   // Recheck the entire inventory, including newly added candidate files;
   // the batch consumes these exact immutable observations, not another read.
   assertFresh();
   transaction(this.#db,()=>{for(const e of selected)this.#binding(e);});
   return {files,reader:{read:id=>{const w=captured.get(id);check(w,'ACCESS_DENIED');return w;}},scope:{...input.scope,folderSelection:{selectionId:input.selectionId,selectionHash:input.selectionHash,reviewRef:input.reviewRef,excludedRefs:exclusions,coverage:coverage.counts}},actors:input.actors};
 }
}
