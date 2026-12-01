import { realpathSync, statSync } from 'node:fs';
import { isAbsolute, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
const check=(x,code)=>{if(!x)throw Error(code);};
// Optional Python 3 standard-library bridge. The model never chooses a
// filename, executable, source ID mapping or working directory.
export class XlsxReader {
  #files;#python;
  constructor({syntheticOnly,allowedFiles,pythonExecutable}){
    check(syntheticOnly===true&&Array.isArray(allowedFiles)&&typeof pythonExecutable==='string'&&isAbsolute(pythonExecutable),'SYNTHETIC_HOST_REQUIRED');
    this.#python=pythonExecutable;
    this.#files=new Map(allowedFiles.map(f=>{
      check(typeof f.id==='string'&&isAbsolute(f.path)&&extname(f.path).toLowerCase()==='.xlsx','INVALID_XLSX_REGISTRATION');
      const path=realpathSync(f.path);return [f.id,{path,original:f.path}];
    }));
  }
  read(id){
    const f=this.#files.get(id);check(f,'ACCESS_DENIED');
    check(realpathSync(f.original)===f.path&&statSync(f.path).isFile(),'SOURCE_PATH_CHANGED');
    const result=spawnSync(this.#python,[fileURLToPath(new URL('./xlsx_bridge.py',import.meta.url)),f.path],{encoding:'utf8',timeout:15000,maxBuffer:32*1024*1024,windowsHide:true,shell:false});
    check(result.status===0&&!result.error,'XLSX_READ_FAILED');
    const snapshot=JSON.parse(result.stdout);return {...snapshot,fileId:id};
  }
}

export class XlsxCopyProvider{
  #reader;#files;#python;
  constructor({syntheticOnly,allowedCopies,forbiddenPaths,pythonExecutable}){
    check(syntheticOnly===true&&Array.isArray(allowedCopies)&&Array.isArray(forbiddenPaths),'SYNTHETIC_HOST_REQUIRED');
    const forbidden=new Set(forbiddenPaths.map(p=>realpathSync(p)));
    this.#files=new Map(allowedCopies.map(f=>{
      check(isAbsolute(f.path)&&extname(f.path).toLowerCase()==='.xlsx','INVALID_XLSX_REGISTRATION');
      const path=realpathSync(f.path);check(!forbidden.has(path),'TARGET_FORBIDDEN');return [f.id,{path,original:f.path}];
    }));
    this.#python=pythonExecutable;
    this.#reader=new XlsxReader({syntheticOnly,allowedFiles:allowedCopies,pythonExecutable});
  }
  read(id){return this.#reader.read(id);}
  writeCells(id,changes,expectedVersion){
    const f=this.#files.get(id);check(f,'TARGET_FORBIDDEN');
    check(realpathSync(f.original)===f.path&&statSync(f.path).isFile(),'SOURCE_PATH_CHANGED');
    check(this.read(id).version===expectedVersion,'STALE_TARGET');
    const result=spawnSync(this.#python,[fileURLToPath(new URL('./xlsx_bridge.py',import.meta.url)),'write-copy',f.path],{input:JSON.stringify({changes,expectedVersion}),encoding:'utf8',timeout:15000,maxBuffer:1024*1024,windowsHide:true,shell:false});
    check(result.status===0&&!result.error,'XLSX_WRITE_FAILED');
  }
}
