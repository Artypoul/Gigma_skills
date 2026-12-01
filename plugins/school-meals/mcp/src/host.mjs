import { lstatSync, realpathSync, readFileSync } from 'node:fs';
import { isAbsolute, dirname } from 'node:path';
import { openDatabase, transaction } from './db/sqlite.mjs';
import { SchoolMealsStore } from './store.mjs';
import { ExportService } from './exports/service.mjs';
import { XlsxReader, XlsxCopyProvider, localPathIdentity } from './integrations/xlsx.mjs';
import { FolderCatalog, prepareFolderRoots } from './integrations/local-folder.mjs';
const check=(x,code)=>{if(!x)throw Error(code);};
const string=x=>typeof x==='string'&&x.trim().length>0&&x.length<=512;
export function privateDirectory(path){
  check(isAbsolute(path),'ABSOLUTE_PRIVATE_PATH_REQUIRED');
  const st=lstatSync(path);check(st.isDirectory()&&!st.isSymbolicLink(),'INVALID_PRIVATE_DIRECTORY');
  if(process.platform!=='win32')check((st.mode&0o077)===0&&st.uid===process.getuid(),'PRIVATE_DIRECTORY_REQUIRED');
  return realpathSync(path);
}
export function readHostConfig(path){
  check(isAbsolute(path),'ABSOLUTE_CONFIG_REQUIRED');
  const st=lstatSync(path);check(st.isFile()&&!st.isSymbolicLink()&&st.size<=1024*1024,'INVALID_HOST_CONFIG');
  if(process.platform!=='win32')check((st.mode&0o077)===0&&st.uid===process.getuid(),'PRIVATE_CONFIG_REQUIRED');
  return JSON.parse(readFileSync(path,'utf8'));
}
export function createSyntheticHost(config){
  check(config?.syntheticOnly===true&&isAbsolute(config.database)&&string(config.school)&&string(config.actor),'SYNTHETIC_HOST_REQUIRED');
  privateDirectory(dirname(config.database));
  // lstat also sees dangling symlinks. Check SQLite sidecars before opening.
  for(const path of [config.database,...['-wal','-shm','-journal'].map(s=>config.database+s)]){
    const st=lstatSync(path,{throwIfNoEntry:false});
    if(!st)continue;
    check(st.isFile()&&!st.isSymbolicLink()&&st.nlink===1,'INVALID_DATABASE_PATH');
    if(process.platform!=='win32')check((st.mode&0o077)===0&&st.uid===process.getuid(),'PRIVATE_DATABASE_REQUIRED');
  }
  // Restrict newly created DB/WAL and backup files on POSIX. Windows ACLs
  // must be configured by the trusted local administrator.
  process.umask(0o077);
  if(config.xlsx)config={...config,xlsx:{...config.xlsx,sources:config.xlsx.sources??[],copies:config.xlsx.copies??[]}};
  const roots=prepareFolderRoots(config);
  const principal={school:config.school,actor:config.actor};
  let reader=null,copyProvider=null;
  const providers=new Map();
  if(config.xlsx){
    const x=config.xlsx;
    check(Array.isArray(x.sources)&&Array.isArray(x.copies)&&Array.isArray(x.forbiddenPaths??[]),'INVALID_XLSX_HOST_CONFIG');
    const sourcePaths=x.sources.map(f=>realpathSync(f.path));
    const sourceIds=new Set(x.sources.map(f=>f.id));
    check(sourceIds.size===x.sources.length&&new Set(x.copies.map(f=>f.id)).size===x.copies.length&&x.copies.every(f=>!sourceIds.has(f.id)),'DUPLICATE_SOURCE_OR_TARGET');
    reader=new XlsxReader({syntheticOnly:true,allowedFiles:x.sources,pythonExecutable:x.pythonExecutable});
    if(x.copies.length){
      copyProvider=new XlsxCopyProvider({syntheticOnly:true,allowedCopies:x.copies,forbiddenPaths:[...sourcePaths,...(x.forbiddenPaths??[])],pythonExecutable:x.pythonExecutable});
      providers.set('xlsx',copyProvider);
    }
  }
  const db=openDatabase(config.database);
  try{
    if(config.xlsx)transaction(db,()=>{
      const bindings=[...config.xlsx.sources.map(f=>({...f,kind:'source'})),...config.xlsx.copies.map(f=>({...f,kind:'copy'}))];
      for(const f of bindings){
        const pathHash=localPathIdentity(f.path);
        const old=db.prepare('SELECT * FROM xlsx_file_bindings WHERE file_id=? OR path_hash=?').all(f.id,pathHash);
        check(old.length===0||old.length===1&&old[0].file_id===f.id&&old[0].path_hash===pathHash&&old[0].kind===f.kind,'XLSX_BINDING_CONFLICT');
        if(f.kind==='source')check(!db.prepare("SELECT 1 FROM export_targets WHERE provider='xlsx' AND file_id=?").get(f.id),'XLSX_BINDING_CONFLICT');
        else check(!db.prepare("SELECT 1 FROM forbidden_targets WHERE provider='xlsx' AND file_id=?").get(f.id),'XLSX_BINDING_CONFLICT');
        if(!old.length)db.prepare('INSERT INTO xlsx_file_bindings VALUES(?,?,?)').run(f.id,pathHash,f.kind);
      }
      if(copyProvider){
        // A v4 database did not record canonical paths. Require the original
        // donor IDs to be bound by trusted configuration before enabling copies.
        const missing=db.prepare(`SELECT file_id FROM forbidden_targets f WHERE provider='xlsx'
          AND NOT EXISTS(SELECT 1 FROM xlsx_file_bindings b WHERE b.file_id=f.file_id AND b.kind='source')
          UNION
          SELECT json_extract(s.payload,'$.workbook.fileId') FROM sources s
          WHERE json_extract(s.payload,'$.workbook.provider')='xlsx' AND NOT EXISTS(
            SELECT 1 FROM xlsx_file_bindings b WHERE b.file_id=json_extract(s.payload,'$.workbook.fileId') AND b.kind='source')
          UNION
          SELECT json_extract(w.value,'$.fileId') FROM sources s JOIN json_each(s.payload,'$.workbooks') w
          WHERE json_extract(w.value,'$.provider')='xlsx' AND NOT EXISTS(
            SELECT 1 FROM xlsx_file_bindings b WHERE b.file_id=json_extract(w.value,'$.fileId') AND b.kind='source')
          LIMIT 1`).get();
        check(!missing,'LEGACY_XLSX_BINDING_REQUIRED');
      }
    });
    const store=new SchoolMealsStore(db,principal);
    const folders=roots.length?new FolderCatalog(db,principal,store,roots,config.xlsx.pythonExecutable):null;
    return {config,db,principal,store,reader,copyProvider,folders,exports:providers.size?new ExportService(db,principal,providers):null};
  }catch(e){db.close();throw e;}
}
