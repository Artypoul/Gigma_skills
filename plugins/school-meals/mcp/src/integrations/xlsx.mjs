import { realpathSync, lstatSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { isAbsolute, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
const check=(x,code)=>{if(!x)throw Error(code);};
export function localPathIdentity(path){
  const canonical=realpathSync(path);
  return createHash('sha256').update(process.platform==='win32'?canonical.toLowerCase():canonical).digest('hex');
}
// Trusted local inventory uses the same bounded, race-checked read for
// unsupported/corrupt Excel files, without attempting to parse them.
export function digestLocalFile(path,python){
  check(isAbsolute(path)&&isAbsolute(python),'INVALID_XLSX_REGISTRATION');
  const r=spawnSync(python,[fileURLToPath(new URL('./xlsx_bridge.py',import.meta.url)),'digest',path],{encoding:'utf8',timeout:15000,maxBuffer:1024,windowsHide:true,shell:false});
  const version=r.stdout?.trim();check(r.status===0&&!r.error&&/^[a-f0-9]{64}$/.test(version??''),'XLSX_READ_FAILED');return version;
}
const validId=id=>typeof id==='string'&&id.trim().length>0&&id.length<=512;
const plainFile=path=>{const s=lstatSync(path);return s.isFile()&&!s.isSymbolicLink()&&s.nlink===1;};
// Optional Python 3 standard-library bridge. The model never chooses a
// filename, executable, source ID mapping or working directory.
export class XlsxReader {
  #files;#python;
  constructor({syntheticOnly,allowedFiles,pythonExecutable}){
    check(syntheticOnly===true&&Array.isArray(allowedFiles)&&typeof pythonExecutable==='string'&&isAbsolute(pythonExecutable),'SYNTHETIC_HOST_REQUIRED');
    this.#python=pythonExecutable;
    this.#files=new Map(allowedFiles.map(f=>{
      check(f&&validId(f.id)&&isAbsolute(f.path)&&extname(f.path).toLowerCase()==='.xlsx','INVALID_XLSX_REGISTRATION');
      check(plainFile(f.path),'INVALID_XLSX_REGISTRATION');
      const path=realpathSync(f.path);check(plainFile(path),'INVALID_XLSX_REGISTRATION');
      return [f.id,{path,original:f.path}];
    }));
    check(this.#files.size===allowedFiles.length&&new Set([...this.#files.values()].map(f=>localPathIdentity(f.path))).size===allowedFiles.length,'XLSX_BINDING_CONFLICT');
  }
  read(id){
    const f=this.#files.get(id);check(f,'ACCESS_DENIED');
    check(plainFile(f.original)&&realpathSync(f.original)===f.path&&plainFile(f.path),'SOURCE_PATH_CHANGED');
    const result=spawnSync(this.#python,[fileURLToPath(new URL('./xlsx_bridge.py',import.meta.url)),f.path],{encoding:'utf8',timeout:15000,maxBuffer:32*1024*1024,windowsHide:true,shell:false});
    check(result.status===0&&!result.error,'XLSX_READ_FAILED');
    const snapshot=JSON.parse(result.stdout);return {...snapshot,fileId:id};
  }
}

export class XlsxCopyProvider{
  #reader;#files;#python;
  constructor({syntheticOnly,allowedCopies,forbiddenPaths,pythonExecutable}){
    check(syntheticOnly===true&&Array.isArray(allowedCopies)&&Array.isArray(forbiddenPaths),'SYNTHETIC_HOST_REQUIRED');
    const forbidden=new Set(forbiddenPaths.map(localPathIdentity));
    this.#files=new Map(allowedCopies.map(f=>{
      check(f&&validId(f.id)&&isAbsolute(f.path)&&extname(f.path).toLowerCase()==='.xlsx','INVALID_XLSX_REGISTRATION');
      check(plainFile(f.path),'TARGET_FORBIDDEN');
      const path=realpathSync(f.path),pathIdentity=localPathIdentity(path);
      check(!forbidden.has(pathIdentity)&&plainFile(path),'TARGET_FORBIDDEN');
      return [f.id,{path,original:f.path,pathIdentity}];
    }));
    check(this.#files.size===allowedCopies.length&&new Set([...this.#files.values()].map(f=>f.pathIdentity)).size===allowedCopies.length,'XLSX_BINDING_CONFLICT');
    this.#python=pythonExecutable;
    this.#reader=new XlsxReader({syntheticOnly,allowedFiles:allowedCopies,pythonExecutable});
  }
  pathIdentity(id){
    const f=this.#files.get(id);check(f,'TARGET_FORBIDDEN');
    check(plainFile(f.original)&&localPathIdentity(f.original)===f.pathIdentity&&plainFile(f.path),'SOURCE_PATH_CHANGED');
    return f.pathIdentity;
  }
  read(id){return {...this.#reader.read(id),pathIdentity:this.pathIdentity(id)};}
  writeCells(id,changes,expectedVersion){
    const f=this.#files.get(id);this.pathIdentity(id);
    check(this.read(id).version===expectedVersion,'STALE_TARGET');
    const result=spawnSync(this.#python,[fileURLToPath(new URL('./xlsx_bridge.py',import.meta.url)),'write-copy',f.path],{input:JSON.stringify({changes,expectedVersion}),encoding:'utf8',timeout:15000,maxBuffer:1024*1024,windowsHide:true,shell:false});
    check(result.status===0&&!result.error,'XLSX_WRITE_FAILED');
  }
}
