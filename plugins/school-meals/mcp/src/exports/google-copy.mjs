const check=(x,code)=>{if(!x)throw Error(code);};
// Separate trusted write credential and exact copy IDs. The credential itself
// must be scoped to copies by the operator; no model-provided IDs or URLs.
export class GoogleSheetsCopyProvider{
  #allowed;#forbidden;#reader;#token;#fetch;
  constructor({syntheticOnly,allowedCopies,forbiddenIds,reader,getWriteToken,fetchImpl=fetch}){
    check(syntheticOnly===true&&Array.isArray(allowedCopies)&&Array.isArray(forbiddenIds)&&typeof reader?.read==='function'&&typeof getWriteToken==='function','SYNTHETIC_HOST_REQUIRED');
    this.#allowed=new Set(allowedCopies);this.#forbidden=new Set(forbiddenIds);this.#reader=reader;this.#token=getWriteToken;this.#fetch=fetchImpl;
  }
  #check(id){check(this.#allowed.has(id)&&!this.#forbidden.has(id)&&/^[A-Za-z0-9_-]{1,256}$/.test(id),'TARGET_FORBIDDEN');}
  async read(id){this.#check(id);return this.#reader.read(id);}
  async writeCells(id,changes,expectedVersion){
    this.#check(id);const before=await this.read(id);check(before.version===expectedVersion,'STALE_TARGET');
    const sheets=new Map(before.sheets.map(s=>[s.id,s])),seen=new Set();
    const requests=changes.map(c=>{
      const s=sheets.get(c.sheetId),key=JSON.stringify([c.sheetId,c.row,c.column]);
      check(s&&/^\d+$/.test(c.sheetId)&&Number.isSafeInteger(Number(c.sheetId))&&Number.isSafeInteger(c.row)&&c.row>=1&&c.row<=s.rowCount&&Number.isSafeInteger(c.column)&&c.column>=1&&c.column<=s.columnCount&&!seen.has(key),'INVALID_TARGET_CELL');seen.add(key);
      check(s.rows[c.row-1].cells[c.column-1].formula===null,'FORMULA_WRITE_FORBIDDEN');
      const v=c.value;
      check(v===null||typeof v==='string'&&v.length<=40000||typeof v==='number'&&Number.isFinite(v),'INVALID_EXPORT_VALUE');
      const userEnteredValue=typeof v==='string'?{stringValue:v}:typeof v==='number'?{numberValue:v}:null;
      return {updateCells:{range:{sheetId:Number(c.sheetId),startRowIndex:c.row-1,endRowIndex:c.row,startColumnIndex:c.column-1,endColumnIndex:c.column},rows:[{values:[userEnteredValue?{userEnteredValue}:{}]}],fields:'userEnteredValue'}};
    });
    check(requests.length<=10000,'EXPORT_TOO_LARGE');
    if(!requests.length)return;
    const token=await this.#token();check(typeof token==='string'&&token.length>0,'MISSING_WRITE_CREDENTIAL');
    const response=await this.#fetch('https://sheets.googleapis.com/v4/spreadsheets/'+encodeURIComponent(id)+':batchUpdate',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({requests,includeSpreadsheetInResponse:false}),redirect:'error',signal:AbortSignal.timeout(15000)});
    check(response.ok,'GOOGLE_WRITE_FAILED');
    await response.body?.cancel();
  }
}
