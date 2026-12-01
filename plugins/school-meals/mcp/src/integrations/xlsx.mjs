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
