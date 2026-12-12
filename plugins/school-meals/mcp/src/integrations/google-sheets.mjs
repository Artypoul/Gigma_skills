import { createHash } from 'node:crypto';
const check=(v,code)=>{if(!v)throw Error(code);};
const maxBody=16*1024*1024;
async function body(response){
  check(response.ok,'GOOGLE_READ_FAILED_'+response.status);
  const reader=response.body?.getReader();check(reader,'GOOGLE_EMPTY_RESPONSE');
  let size=0;const chunks=[];
  try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;check(size<=maxBody,'GOOGLE_RESPONSE_TOO_LARGE');chunks.push(Buffer.from(value));}}
  finally{await reader.cancel().catch(()=>{});}
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}
const entered=c=>c?.userEnteredValue??{};
function value(c){
  const v=c?.effectiveValue??entered(c);
  if(Object.hasOwn(v,'numberValue'))return {value:v.numberValue,type:'number'};
  if(Object.hasOwn(v,'stringValue'))return {value:v.stringValue,type:'string'};
  if(Object.hasOwn(v,'boolValue'))return {value:v.boolValue,type:'boolean'};
  if(Object.hasOwn(v,'errorValue'))return {value:null,type:'error'};
  return {value:null,type:'blank'};
}
function a1Column(n){let out='';while(n){n--;out=String.fromCharCode(65+n%26)+out;n=Math.floor(n/26);}return out;}
const metadataFields='spreadsheetId,properties(locale,timeZone),sheets(properties,merges,protectedRanges,basicFilter,conditionalFormats)';
const gridFields='spreadsheetId,sheets(properties(sheetId,title,gridProperties,hidden),data(startRow,startColumn,rowData(values(userEnteredValue,effectiveValue,formattedValue,userEnteredFormat,effectiveFormat,note,dataValidation,textFormatRuns,hyperlink)),rowMetadata(hiddenByUser,hiddenByFilter,pixelSize),columnMetadata(hiddenByUser,hiddenByFilter,pixelSize)))';
// Only a trusted local administrator constructs the reader with an allowlist
// and read-only credential callback. It is not reachable through model tools.
export class GoogleSheetsReader {
  #allowed;#token;#fetch;
  constructor({syntheticOnly,allowedFiles,getReadOnlyToken,fetchImpl=fetch}){
    check(syntheticOnly===true&&Array.isArray(allowedFiles)&&typeof getReadOnlyToken==='function','SYNTHETIC_HOST_REQUIRED');
    this.#allowed=new Map(allowedFiles.map(f=>[f.id,new Set(f.sheetIds)]));this.#token=getReadOnlyToken;this.#fetch=fetchImpl;
  }
  async #get(id,params,token){
    const url=new URL('https://sheets.googleapis.com/v4/spreadsheets/'+encodeURIComponent(id));
    for(const [k,v] of Object.entries(params))url.searchParams.set(k,v);
    return body(await this.#fetch(url,{method:'GET',headers:{Authorization:'Bearer '+token,Accept:'application/json'},redirect:'error',signal:AbortSignal.timeout(15000)}));
  }
  async read(id){
    const selected=this.#allowed.get(id);check(selected?.size>0&&/^[A-Za-z0-9_-]{1,256}$/.test(id),'ACCESS_DENIED');
    const token=await this.#token();check(typeof token==='string'&&token.length>0,'MISSING_READ_CREDENTIAL');
    const metadata=await this.#get(id,{fields:metadataFields,includeGridData:'false'},token);
    check(metadata.spreadsheetId===id&&Array.isArray(metadata.sheets),'INVALID_GOOGLE_METADATA');
    const descriptors=metadata.sheets.filter(s=>selected.has(String(s.properties?.sheetId)));
    check(descriptors.length===selected.size&&new Set(descriptors.map(s=>s.properties.sheetId)).size===selected.size,'INCOMPLETE_GOOGLE_SHEETS');
    const sheets=[];let total=0;
    for(const descriptor of descriptors){
      const p=descriptor.properties,g=p.gridProperties;
      check(p.sheetType==='GRID'&&typeof p.title==='string'&&Number.isSafeInteger(g?.rowCount)&&g.rowCount>0&&g.rowCount<=10000&&Number.isSafeInteger(g.columnCount)&&g.columnCount>0&&g.columnCount<=256,'UNSUPPORTED_GOOGLE_GRID');
      total+=g.rowCount*g.columnCount;check(total<=100000,'WORKBOOK_TOO_LARGE');
      const range="'"+p.title.replace(/'/g,"''")+"'!A1:"+a1Column(g.columnCount)+g.rowCount;
      const data=await this.#get(id,{fields:gridFields,includeGridData:'true',ranges:range},token);
      check(data.spreadsheetId===id&&data.sheets?.length===1,'INCOMPLETE_GOOGLE_GRID');
      const sh=data.sheets[0],grid=sh.data?.[0],gp=sh.properties?.gridProperties;
      check(sh.properties?.sheetId===p.sheetId&&sh.properties.title===p.title&&gp?.rowCount===g.rowCount&&gp.columnCount===g.columnCount&&sh.data.length===1&&(grid.startRow??0)===0&&(grid.startColumn??0)===0,'STALE_OR_INCOMPLETE_GOOGLE_GRID');
      const rd=grid.rowData??[],rm=grid.rowMetadata??[],cm=grid.columnMetadata??[];
      check(rd.length<=g.rowCount&&rm.length<=g.rowCount&&cm.length<=g.columnCount&&rd.every(r=>(r.values??[]).length<=g.columnCount),'INVALID_GOOGLE_GRID');
      // The Sheets API represents omitted trailing CellData as blank. The
      // independently read grid properties determine the explicit coverage.
      const rows=Array.from({length:g.rowCount},(_,i)=>({index:i+1,hidden:!!(rm[i]?.hiddenByUser||rm[i]?.hiddenByFilter),metadata:rm[i]??{},cells:Array.from({length:g.columnCount},(_,j)=>{
        const c=rd[i]?.values?.[j]??{};
        return {column:j+1,...value(c),formula:entered(c).formulaValue??null,raw:c};
      })}));
      sheets.push({id:String(p.sheetId),title:p.title,rowCount:g.rowCount,columnCount:g.columnCount,hidden:!!p.hidden,rows,columnMetadata:cm,structure:descriptor});
    }
    const after=await this.#get(id,{fields:metadataFields,includeGridData:'false'},token);
    // Metadata alone is not a provider CAS. This is a captured observation,
    // not proof that no human edit occurred while multiple ranges were read.
    const fp=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
    check(fp(after)===fp(metadata),'STALE_GOOGLE_METADATA');
    const result={provider:'google-sheets',fileId:id,sheets,metadata};
    return {...result,version:fp(result)};
  }
}
