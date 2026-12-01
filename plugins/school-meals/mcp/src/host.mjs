import { lstatSync, realpathSync, readFileSync, existsSync } from 'node:fs';
import { isAbsolute, dirname } from 'node:path';
import { openDatabase } from './db/sqlite.mjs';
import { SchoolMealsStore } from './store.mjs';
import { ExportService } from './exports/service.mjs';
import { XlsxReader, XlsxCopyProvider } from './integrations/xlsx.mjs';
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
  if(existsSync(config.database)){
    const st=lstatSync(config.database);check(st.isFile()&&!st.isSymbolicLink(),'INVALID_DATABASE_PATH');
    if(process.platform!=='win32')check((st.mode&0o077)===0&&st.uid===process.getuid(),'PRIVATE_DATABASE_REQUIRED');
  }
  // Restrict newly created DB/WAL and backup files on POSIX. Windows ACLs
  // must be configured by the trusted local administrator.
  process.umask(0o077);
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
    return {config,db,principal,store:new SchoolMealsStore(db,principal),reader,copyProvider,exports:providers.size?new ExportService(db,principal,providers):null};
  }catch(e){db.close();throw e;}
}
