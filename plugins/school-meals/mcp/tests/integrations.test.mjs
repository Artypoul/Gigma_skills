import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, realpathSync, copyFileSync, readFileSync, writeFileSync, linkSync, unlinkSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { GoogleSheetsReader } from '../src/integrations/google-sheets.mjs';
import { GoogleSheetsCopyProvider } from '../src/exports/google-copy.mjs';
import { XlsxReader, XlsxCopyProvider } from '../src/integrations/xlsx.mjs';
import { rosterFromWorkbook, attendanceFromWorkbook, matchesDateHeader } from '../src/integrations/workbook.mjs';
function book(rows){
  const width=rows[0].length;
  return {fileId:'fake',version:'1',sheets:[{id:'7',title:'Synthetic',rowCount:rows.length,columnCount:width,rows:rows.map((values,i)=>({index:i+1,hidden:i===2,cells:values.map((value,j)=>({column:j+1,value,formula:null,type:typeof value}))}))}]};
}
const scope={year:'2026',category:'benefit',mealType:'lunch',start:'2026-11-01',end:'2026-11-30'};
test('dynamic semantic headers, repeated blocks, hidden pupils and physical coverage',()=>{
  const workbook=book([['Класс','ФИО','ID'],['7 A','Synthetic A','a'],['7 A','Synthetic B','b'],['Класс','ФИО','ID'],['7 B','Synthetic C','c'],['Итого',null,null]]);
  const mapping={sheets:[{sheetId:'7',serviceRows:[6],blocks:[{header:1,first:2,last:3,classLabels:['Класс'],externalIdLabels:['ID'],externalIdNamespace:'test'},{header:4,first:5,last:5,classLabels:['Класс'],externalIdLabels:['ID'],externalIdNamespace:'test'}]}]};
  const p=rosterFromWorkbook(workbook,mapping,scope);
  assert.equal(p.inventory.length,6);assert.deepEqual(p.rows.filter(r=>r.kind==='student').map(r=>r.name),['Synthetic A','Synthetic B','Synthetic C']);
  assert.throws(()=>rosterFromWorkbook(workbook,{sheets:[{...mapping.sheets[0],blocks:[mapping.sheets[0].blocks[0]]}]},scope),/UNCLASSIFIED_PHYSICAL_ROW/);
  const broken=structuredClone(workbook);broken.sheets[0].rows.pop();assert.throws(()=>rosterFromWorkbook(broken,mapping,scope),/INCOMPLETE_WORKBOOK/);
});
test('attendance uses complete dates, explicit legends and confirmed identity, not column position',()=>{
  const workbook=book([['ФИО',3,2],['Synthetic A',null,8]]);
  const cfg={sheets:[{sheetId:'7',blocks:[{header:1,first:2,last:2,className:'7 A',dateHeaders:[{column:2,date:'2026-11-03'},{column:3,date:'2026-11-02'}],monthAnchor:'2026-11',complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
  const roster={versionId:'r',entries:[{name:'Synthetic A',class:'7 A',studentId:'a'}]};
  const p=attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r',start:'2026-11-02',end:'2026-11-03'});
  assert.deepEqual(p.observations.map(o=>[o.date,o.raw]),[['2026-11-03',null],['2026-11-02',8]]);
  cfg.sheets[0].blocks[0].dateHeaders[0].date='2026-11-04';
  assert.throws(()=>attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r'}),/DATE_HEADER_MISMATCH/);
});
test('Google read adapter: allowlist, independent grid dimensions, blank cells and formulas',async()=>{
  const meta={spreadsheetId:'synthetic',sheets:[{properties:{sheetId:7,title:"Test's",sheetType:'GRID',gridProperties:{rowCount:3,columnCount:2}}}]};
  const calls=[];
  const fetchImpl=async(url,opts)=>{
    calls.push(url);assert.equal(opts.method,'GET');assert.equal(opts.redirect,'error');
    return Response.json(url.searchParams.get('includeGridData')==='false'?meta:{spreadsheetId:'synthetic',sheets:[{properties:meta.sheets[0].properties,data:[{rowData:[{values:[{userEnteredValue:{stringValue:'Synthetic'}},{userEnteredValue:{formulaValue:'=1+1'},effectiveValue:{numberValue:2}}]}],rowMetadata:[{}, {hiddenByUser:true}]}]}]});
  };
  const reader=new GoogleSheetsReader({syntheticOnly:true,allowedFiles:[{id:'synthetic',sheetIds:['7']}],getReadOnlyToken:async()=>'synthetic-token',fetchImpl});
  await assert.rejects(reader.read('not-allowed'),/ACCESS_DENIED/);
  const w=await reader.read('synthetic');
  assert.equal(calls.length,3);assert.equal(calls[1].searchParams.get('ranges'),"'Test''s'!A1:B3");
  assert.equal(w.sheets[0].rows.length,3);assert.equal(w.sheets[0].rows[1].hidden,true);
  assert.equal(w.sheets[0].rows[0].cells[1].formula,'=1+1');assert.equal(w.sheets[0].rows[2].cells[1].value,null);
});
test('XLSX actual ZIP/XML read: shared strings, formulas, hidden rows, explicit blanks',t=>{
  const python=process.env.SCHOOL_MEALS_TEST_PYTHON;
  assert.ok(python,'CI must provide an absolute Python executable');
  const dir=mkdtempSync(join(tmpdir(),'school-xlsx-'));t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const path=join(dir,'synthetic.xlsx');
  const code=[
    'import zipfile,sys',
    'z=zipfile.ZipFile(sys.argv[1],"w",zipfile.ZIP_DEFLATED)',
    'z.writestr("[Content_Types].xml","<Types/>")',
    'z.writestr("xl/workbook.xml",\'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Test" sheetId="1" r:id="rId1"/></sheets></workbook>\')',
    'z.writestr("xl/_rels/workbook.xml.rels",\'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>\')',
    'z.writestr("xl/sharedStrings.xml",\'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Synthetic</t></si></sst>\')',
    'z.writestr("xl/worksheets/sheet1.xml",\'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><dimension ref="A1:C3"/><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><f>1+1</f><v>2</v></c></row><row r="2" hidden="1"><c r="C2"><v>8</v></c></row></sheetData><mergeCells count="1"><mergeCell ref="A2:B2"/></mergeCells></worksheet>\')',
    'z.close()'
  ].join('\n');
  assert.equal(spawnSync(python,['-c',code,path]).status,0);
  const reader=new XlsxReader({syntheticOnly:true,allowedFiles:[{id:'test',path}],pythonExecutable:realpathSync(python)});
  assert.throws(()=>reader.read('other'),/ACCESS_DENIED/);
  const w=reader.read('test');assert.equal(w.sheets[0].rows[0].cells[0].value,'Synthetic');
  assert.equal(w.sheets[0].rows[0].cells[1].formula,'=1+1');assert.equal(w.sheets[0].rows[1].hidden,true);
  assert.equal(w.sheets[0].rows[2].cells[2].value,null);assert.equal(w.sheets[0].rows[1].cells[2].value,8);
  const copy=join(dir,'copy.xlsx'),original=readFileSync(path);copyFileSync(path,copy);
  const writer=new XlsxCopyProvider({syntheticOnly:true,allowedCopies:[{id:'copy',path:copy}],forbiddenPaths:[path],pythonExecutable:realpathSync(python)});
  const before=writer.read('copy');writer.writeCells('copy',[{sheetId:'1',row:3,column:3,value:7}],before.version);
  const backups=readdirSync(dir).filter(name=>name.startsWith('.school-meals-recovery-')&&name.endsWith('.bak'));
  assert.equal(backups.length,1);assert.deepEqual(readFileSync(join(dir,backups[0])),original);
  const after=writer.read('copy');assert.equal(after.sheets[0].rows[2].cells[2].value,7);assert.equal(after.sheets[0].rows[0].cells[1].formula,'=1+1');assert.deepEqual(readFileSync(path),original);assert.deepEqual(after.sheets[0].structure.mergeCells,before.sheets[0].structure.mergeCells);
  assert.throws(()=>writer.writeCells('copy',[{sheetId:'1',row:2,column:1,value:4}],after.version),/XLSX_WRITE_FAILED/);
  assert.throws(()=>writer.writeCells('copy',[{sheetId:'1',row:1,column:2,value:4}],after.version),/XLSX_WRITE_FAILED/);
  assert.throws(()=>writer.writeCells('copy',[{sheetId:'1',row:3,column:3,value:'😀'.repeat(16384)}],after.version),/XLSX_WRITE_FAILED/);
  assert.equal(writer.read('copy').version,after.version);
});

test('Google copy write uses only userEnteredValue field mask and literal strings',async()=>{
  let request;
  const snapshot={fileId:'copy',version:'1',sheets:[{id:'7',rowCount:1,columnCount:1,rows:[{cells:[{formula:null}]}]}]};
  const writer=new GoogleSheetsCopyProvider({syntheticOnly:true,allowedCopies:['copy','original'],forbiddenIds:['original'],reader:{read:async()=>snapshot},getWriteToken:async()=>'synthetic',fetchImpl:async(url,opts)=>{request={url,opts};return new Response('{}');}});
  await assert.rejects(writer.writeCells('original',[],'1'),/TARGET_FORBIDDEN/);
  await writer.writeCells('copy',[{sheetId:'7',row:1,column:1,value:'=do not execute'}],'1');
  const edit=JSON.parse(request.opts.body).requests[0].updateCells;
  assert.equal(edit.fields,'userEnteredValue');assert.deepEqual(edit.rows[0].values[0].userEnteredValue,{stringValue:'=do not execute'});
  await assert.rejects(writer.writeCells('copy',[],'wrong'),/STALE_TARGET/);
});

test('trusted stable donor IDs are namespace-scoped and override name changes, not conflicting decisions',()=>{
  const workbook=book([['ФИО','ID',2],['Renamed Student','a',8]]);
  const cfg={sheets:[{sheetId:'7',blocks:[{header:1,first:2,last:2,className:'7 A',externalIdLabels:['ID'],externalIdNamespace:'test',dateHeaders:[{column:3,date:'2026-11-02'}],monthAnchor:'2026-11',complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
  const roster={versionId:'r',entries:[{name:'Synthetic A',class:'7 A',studentId:'a',externalIds:[{namespace:'test',externalId:'a'}]},{name:'Synthetic B',class:'7 A',studentId:'b',externalIds:[{namespace:'other',externalId:'a'}]}]};
  assert.equal(attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r'}).observations[0].studentId,'a');
  cfg.identities=[{rowKey:'7:2',studentId:'b',ref:'conflicting'}];
  assert.throws(()=>attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r'}),/IDENTITY_DECISION_CONFLICT/);
  delete cfg.identities;cfg.sheets[0].blocks[0].externalIdNamespace='unknown';
  assert.equal(attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r'}).observations.length,0);
});

test('unidentified homonym emits candidate conflicts, never assigns the same raw value',()=>{
  const workbook=book([['ФИО','ID',2],['Same Name','a',8],['Same Name','b',null],['Same Name',null,5]]);
  const cfg={sheets:[{sheetId:'7',blocks:[{header:1,first:2,last:4,className:'7 A',externalIdLabels:['ID'],externalIdNamespace:'test',dateHeaders:[{column:3,date:'2026-11-02'}],monthAnchor:'2026-11',complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
  const roster={versionId:'r',entries:['a','b'].map(id=>({name:'Same Name',class:'7 A',studentId:id,externalIds:[{namespace:'test',externalId:id}]}))};
  const p=attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r'});
  assert.equal(p.observations.length,4);
  const uncertain=p.observations.filter(o=>o.identityConflict);
  assert.deepEqual(uncertain.map(o=>o.studentId),['a','b']);
  assert.ok(uncertain.every(o=>o.raw===null&&!o.complete&&o.originRef==='7:4:3'));
  assert.equal(new Set(p.observations.map(o=>o.ref)).size,4);
  assert.equal(p.unmatchedSourceRows[0].code,'AMBIGUOUS_DONOR');
});

test('date-scoped name matching uses historical class and preserves the full workbook',()=>{
  const workbook=book([['ФИО','2026-10-30','2026-11-02','2026-11-03'],['Synthetic A',8,2,null]]);
  const cfg={sheets:[{sheetId:'7',blocks:[{header:1,first:2,last:2,className:'7 A',dateHeaders:[{column:2,date:'2026-10-30'},{column:3,date:'2026-11-02'},{column:4,date:'2026-11-03'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
  const roster={versionId:'r',entries:[{name:'Synthetic A',class:'7 B',studentId:'a',memberships:[{start:'2026-09-01',end:'2026-11-02',class:'7 A'},{start:'2026-11-03',end:'2026-11-30',class:'7 B'}]}]};
  const result=attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r',start:'2026-11-01',end:'2026-11-02'});
  assert.deepEqual(result.observations.map(o=>[o.date,o.studentId,o.raw]),[['2026-11-02','a',2]]);
  assert.equal(result.workbook.sheets[0].rows[1].cells[1].value,8);
});
test('known stable ID with missing donor class generates uncertainty instead of disappearing',()=>{
  const workbook=book([['ФИО','Класс','ID','2026-11-02'],['Renamed Student',null,'a',8]]);
  const cfg={sheets:[{sheetId:'7',blocks:[{header:1,first:2,last:2,classLabels:['Класс'],externalIdLabels:['ID'],externalIdNamespace:'test',dateHeaders:[{column:4,date:'2026-11-02'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
  const roster={versionId:'r',entries:[{name:'Synthetic A',class:'7 A',studentId:'a',externalIds:[{namespace:'test',externalId:'a'}]}]};
  const result=attendanceFromWorkbook(workbook,cfg,roster,{rosterId:'r'});
  assert.equal(result.observations.length,1);assert.equal(result.observations[0].studentId,'a');
  assert.equal(result.observations[0].identityConflict,true);assert.equal(result.observations[0].raw,null);
});


test('formula caches cannot establish dates, identity or class and errors are not empty service rows',()=>{
  const w=book([['ФИО','Класс','ID','2026-11-02'],['Synthetic A','7 A','a',8],[null,null,null,null]]);
  const mapping={sheets:[{sheetId:'7',blocks:[{header:1,first:2,last:2,classLabels:['Класс'],externalIdLabels:['ID'],externalIdNamespace:'test',dateHeaders:[{column:4,date:'2026-11-02'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
  const roster={versionId:'r',entries:[{name:'Synthetic A',class:'7 A',studentId:'a',externalIds:[{namespace:'test',externalId:'a'}]}]};
  const read=x=>attendanceFromWorkbook(x,mapping,roster,{rosterId:'r'});
  assert.equal(read(w).observations.length,1);
  for(const column of [0,1,2,3]){
    const x=structuredClone(w);x.sheets[0].rows[0].cells[column].formula='=STALE()';
    assert.throws(()=>read(x),/UNVERIFIED_HEADER/);
  }
  for(const column of [0,1,2]){
    const x=structuredClone(w);x.sheets[0].rows[1].cells[column].formula='=STALE()';
    assert.throws(()=>read(x),/UNVERIFIED_IDENTITY_CELL/);
  }
  const x=structuredClone(w);x.sheets[0].rows[2].cells[0].type='error';
  assert.throws(()=>read(x),/UNCLASSIFIED_PHYSICAL_ROW/);
  const daily=structuredClone(w);daily.sheets[0].rows[1].cells[3].formula='=STALE()';
  assert.equal(read(daily).observations[0].complete,false);
});

test('Excel serial dates respect both epochs, reject the fictitious leap day and out-of-range numbers',()=>{
  const w=book([['ФИО',0],['Synthetic A',8]]),roster={versionId:'r',entries:[{name:'Synthetic A',class:'7 A',studentId:'a'}]};
  const block={header:1,first:2,last:2,className:'7 A',dateHeaders:[{column:2,date:'1904-01-01'}],excelSerialDates:true,complete:true,blankIsPresent:true,nIsAbsence:true};
  const read=()=>attendanceFromWorkbook(w,{sheets:[{sheetId:'7',blocks:[block]}]},roster,{rosterId:'r'});
  w.sheets[0].date1904=true;assert.equal(read().observations[0].date,'1904-01-01');
  w.sheets[0].date1904=false;w.sheets[0].rows[0].cells[1].value=59;block.dateHeaders[0].date='1900-02-28';assert.equal(read().observations[0].date,'1900-02-28');
  w.sheets[0].rows[0].cells[1].value=60;assert.throws(read,/DATE_HEADER_MISMATCH/);
  w.sheets[0].rows[0].cells[1].value=Number.MAX_SAFE_INTEGER;assert.throws(read,/DATE_HEADER_MISMATCH/);
});

test('XLSX reader rejects shared worksheet parts and expanded shared-string output before accepting a snapshot',t=>{
  const python=realpathSync(process.env.SCHOOL_MEALS_TEST_PYTHON),dir=mkdtempSync(join(tmpdir(),'school-bad-xlsx-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const path=join(dir,'bad.xlsx');
  const script=String.raw`import sys,zipfile
ns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
mode=sys.argv[2]
sheets='<sheet name="A" sheetId="1" r:id="rId1"/>'
if mode=="alias": sheets+='<sheet name="B" sheetId="2" r:id="rId1"/>'
rows='<row r="1"><c r="A1"><v>1</v></c></row>'
if mode=="expanded": rows=''.join('<row r="%d"><c r="A%d" t="s"><v>0</v></c></row>'%(i,i) for i in range(1,1200))
with zipfile.ZipFile(sys.argv[1],"w",zipfile.ZIP_STORED) as z:
    z.writestr("[Content_Types].xml","<Types/>")
    z.writestr("xl/workbook.xml",'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets>'+sheets+'</sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels",'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="'+rel+'/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/worksheets/sheet1.xml",'<worksheet xmlns="'+ns+'"><sheetData>'+rows+'</sheetData></worksheet>')
    if mode=="expanded": z.writestr("xl/sharedStrings.xml",'<sst xmlns="'+ns+'"><si><t>'+'a'*32767+'</t></si></sst>')
`;
  for(const mode of ['alias','expanded']){
    assert.equal(spawnSync(python,['-c',script,path,mode]).status,0);
    const reader=new XlsxReader({syntheticOnly:true,allowedFiles:[{id:'bad',path}],pythonExecutable:python});
    assert.throws(()=>reader.read('bad'),/XLSX_READ_FAILED/);
  }
});


test('local XLSX registrations refuse hardlink aliases and refuse newly linked files',t=>{
  const python=realpathSync(process.env.SCHOOL_MEALS_TEST_PYTHON),dir=mkdtempSync(join(tmpdir(),'school-alias-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const path=join(dir,'source.xlsx'),alias=join(dir,'alias.xlsx');writeFileSync(path,'synthetic');
  const opts={syntheticOnly:true,allowedFiles:[{id:'source',path}],pythonExecutable:python};
  const reader=new XlsxReader(opts);linkSync(path,alias);
  assert.throws(()=>new XlsxReader(opts),/INVALID_XLSX_REGISTRATION/);
  assert.throws(()=>reader.read('source'),/SOURCE_PATH_CHANGED/);
  assert.throws(()=>new XlsxCopyProvider({syntheticOnly:true,allowedCopies:[{id:'copy',path:alias}],forbiddenPaths:[path],pythonExecutable:python}),/TARGET_FORBIDDEN/);
  unlinkSync(alias);
});


test('literal date-time headers must contain a real time; serial and explicit month mapping are shared',()=>{
  assert.equal(matchesDateHeader('2026-11-02Tgarbage','2026-11-02'),false);
  assert.equal(matchesDateHeader('2026-11-02T25:00','2026-11-02'),false);
  assert.equal(matchesDateHeader('2026-11-02T08:30:00Z','2026-11-02'),true);
  assert.equal(matchesDateHeader(2,'2026-11-02'),false);
  assert.equal(matchesDateHeader(2,'2026-11-02',{monthAnchor:'2026-11'}),true);
  assert.equal(matchesDateHeader(0,'1904-01-01',{serial:true,date1904:true}),true);
});

function rangedXlsx(t,body,shared=null){
  const python=realpathSync(process.env.SCHOOL_MEALS_TEST_PYTHON),dir=mkdtempSync(join(tmpdir(),'school-ranged-xlsx-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const path=join(dir,'source.xlsx');
  const script=String.raw`import json,sys,zipfile
data=json.loads(sys.stdin.buffer.read().decode("utf-8"))
ns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
with zipfile.ZipFile(sys.argv[1],"w",zipfile.ZIP_STORED) as z:
    z.writestr("[Content_Types].xml","<Types/>")
    z.writestr("xl/workbook.xml",'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets><sheet name="Synthetic" sheetId="1" r:id="r1"/></sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels",'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="'+rel+'/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/worksheets/sheet1.xml",'<worksheet xmlns="'+ns+'">'+data["body"]+'</worksheet>')
    if data["shared"] is not None: z.writestr("xl/sharedStrings.xml",'<sst xmlns="'+ns+'">'+data["shared"]+'</sst>')
`;
  // Exercise UTF-8 fixture intake under a legacy Windows stream encoding on every OS.
  const created=spawnSync(python,['-c',script,path],{input:JSON.stringify({body,shared}),encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'cp1252'}});
  assert.equal(created.status,0,created.error?.message||created.stderr||'XLSX fixture creation failed');
  const reader=new XlsxReader({syntheticOnly:true,allowedFiles:[{id:'source',path}],pythonExecutable:python});
  const copy=join(dir,'copy.xlsx');copyFileSync(path,copy);
  const writer=new XlsxCopyProvider({syntheticOnly:true,allowedCopies:[{id:'copy',path:copy}],forbiddenPaths:[path],pythonExecutable:python});
  return {reader,writer,path,copy};
}
const inlineCell=(ref,text)=>`<c r="${ref}" t="inlineStr"><is><t>${text}</t></is></c>`;
const dailyHeader='<row r="1">'+inlineCell('A1','ФИО')+inlineCell('B1','Класс')+inlineCell('C1','2026-11-02')+'</row>';
const rangeRoster={versionId:'r',entries:['A','B','C'].map((name,i)=>({name:'Synthetic '+name,class:'7 A',studentId:String(i)}))};
const rangeMapping={sheets:[{sheetId:'1',serviceRows:[5],blocks:[{header:1,first:2,last:4,classLabels:['Класс'],dateHeaders:[{column:3,date:'2026-11-02'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};

test('array and data-table ranges keep cached and omitted members uncertain and unwritable',t=>{
  for(const kind of ['array','dataTable']){
    const formula=kind==='array'?'<f t="array" ref="C2:C5">{8;8;8;8}</f>':'<f t="dataTable" ref="C2:C5" r1="D1"/>';
    const rows=['A','B','C'].map((name,i)=>`<row r="${i+2}">`+inlineCell('A'+(i+2),'Synthetic '+name)+inlineCell('B'+(i+2),'7 A')+(i===0?`<c r="C2">${formula}<v>8</v></c>`:i===1?'<c r="C3"><v>8</v></c>':'')+'</row>').join('');
    const f=rangedXlsx(t,'<sheetData>'+dailyHeader+rows+'</sheetData>'),original=readFileSync(f.path);
    const w=f.reader.read('source'),range={kind,anchor:'C2',ref:'C2:C5'};
    assert.equal(w.sheets[0].rowCount,5,'formula range extends beyond physical rows');
    for(let i=1;i<=4;i++)assert.deepEqual(w.sheets[0].rows[i].cells[2].formulaRange,range);
    assert.equal(w.sheets[0].rows[2].cells[2].formula,null,'no fabricated follower expression');
    assert.equal(w.sheets[0].rows[3].cells[2].value,null,'omitted follower stays a cacheless formula result');
    const result=attendanceFromWorkbook(w,rangeMapping,rangeRoster,{rosterId:'r'});
    assert.equal(result.observations.length,3);assert.ok(result.observations.every(o=>o.complete===false));
    const before=f.writer.read('copy'),bytes=readFileSync(f.copy);
    for(const row of [2,3,4,5]){
      assert.throws(()=>f.writer.writeCells('copy',[{sheetId:'1',row,column:3,value:1}],before.version),/XLSX_WRITE_FAILED/);
      assert.deepEqual(readFileSync(f.copy),bytes);
    }
    assert.deepEqual(readFileSync(f.path),original);
    f.writer.writeCells('copy',[{sheetId:'1',row:5,column:2,value:'layout'}],before.version);
    const after=f.writer.read('copy');
    assert.deepEqual(after.sheets[0].rows[1].cells[2],before.sheets[0].rows[1].cells[2]);
    assert.deepEqual(after.sheets[0].rows[2].cells[2],before.sheets[0].rows[2].cells[2]);
  }
});

test('shared formula rectangles retain explicit literal and formula overrides',t=>{
  const f=rangedXlsx(t,'<sheetData><row r="1"><c r="A1"><f t="shared" si="0" ref="A1:A4">1+1</f><v>2</v></c></row><row r="2"><c r="A2"><v>8</v></c></row><row r="3"><c r="A3"><f>3+1</f><v>4</v></c></row><row r="4"><c r="A4"><f t="shared" si="0"/><v>2</v></c></row></sheetData>');
  const before=f.writer.read('copy');
  assert.equal(before.sheets[0].rows[1].cells[0].formula,null);
  assert.equal(before.sheets[0].rows[1].cells[0].formulaRange,undefined);
  assert.equal(before.sheets[0].rows[2].cells[0].formula,'=3+1');
  assert.equal(before.sheets[0].rows[3].cells[0].formula,'=');
  f.writer.writeCells('copy',[{sheetId:'1',row:2,column:1,value:1}],before.version);
  const after=f.writer.read('copy');assert.equal(after.sheets[0].rows[1].cells[0].value,1);
  for(const row of [1,3,4])assert.throws(()=>f.writer.writeCells('copy',[{sheetId:'1',row,column:1,value:1}],after.version),/XLSX_WRITE_FAILED/);
});

test('ranged XLSX cells cannot establish semantic headers or pupil identity',()=>{
  for(const property of ['formulaRange','mergedRange']){
    const w=book([['ФИО','Класс','2026-11-02'],['Synthetic A','7 A',8]]);
    const cfg={sheets:[{sheetId:'7',blocks:[{header:1,first:2,last:2,classLabels:['Класс'],dateHeaders:[{column:3,date:'2026-11-02'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
    const read=x=>attendanceFromWorkbook(x,cfg,rangeRoster,{rosterId:'r'});
    for(const column of [0,1,2]){
      const x=structuredClone(w);x.sheets[0].rows[0].cells[column][property]={anchor:'A1',ref:'A1:C1',...(property==='formulaRange'?{kind:'array'}:{})};
      assert.throws(()=>read(x),/UNVERIFIED_HEADER/);
    }
    for(const column of [0,1]){
      const x=structuredClone(w);x.sheets[0].rows[1].cells[column][property]={anchor:'A2',ref:'A2:B2',...(property==='formulaRange'?{kind:'array'}:{})};
      assert.throws(()=>read(x),/UNVERIFIED_IDENTITY_CELL/);
    }
  }
});

test('merged daily ranges never supply individual presence, absence or blank evidence',t=>{
  for(const ref of ['C2:D2','C2:C3']){
    const header=dailyHeader.replace('</row>',inlineCell('D1','2026-11-03')+'</row>');
    const rows='<row r="2">'+inlineCell('A2','Synthetic A')+inlineCell('B2','7 A')+'<c r="C2"><v>8</v></c></row><row r="3">'+inlineCell('A3','Synthetic B')+inlineCell('B3','7 A')+'</row>';
    const f=rangedXlsx(t,'<sheetData>'+header+rows+'</sheetData><mergeCells count="1"><mergeCell ref="'+ref+'"/></mergeCells>');
    const w=f.reader.read('source'),cfg={sheets:[{sheetId:'1',blocks:[{header:1,first:2,last:3,classLabels:['Класс'],dateHeaders:[{column:3,date:'2026-11-02'},{column:4,date:'2026-11-03'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
    const members=ref==='C2:D2'?[[2,3],[2,4]]:[[2,3],[3,3]];
    for(const [row,col] of members)assert.deepEqual(w.sheets[0].rows[row-1].cells[col-1].mergedRange,{anchor:'C2',ref});
    const obs=attendanceFromWorkbook(w,cfg,rangeRoster,{rosterId:'r'}).observations;
    for(const [row,col] of members)assert.equal(obs.find(o=>o.ref===`1:${row}:${col}`).complete,false);
    assert.equal(obs.filter(o=>o.complete).length,2,'unmerged cells remain eligible literal observations');
    const bytes=readFileSync(f.copy),before=f.writer.read('copy');
    for(const [row,column] of members){
      assert.throws(()=>f.writer.writeCells('copy',[{sheetId:'1',row,column,value:1}],before.version),/XLSX_WRITE_FAILED/);
      assert.deepEqual(readFileSync(f.copy),bytes);
    }
  }
  const layout=rangedXlsx(t,'<sheetData>'+dailyHeader+'<row r="2">'+inlineCell('A2','Synthetic A')+inlineCell('B2','7 A')+'<c r="C2"><v>8</v></c></row><row r="3">'+inlineCell('A3','Layout')+'</row></sheetData><mergeCells count="1"><mergeCell ref="A3:B3"/></mergeCells>');
  const cfg={sheets:[{sheetId:'1',serviceRows:[3],blocks:[{header:1,first:2,last:2,classLabels:['Класс'],dateHeaders:[{column:3,date:'2026-11-02'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
  assert.equal(attendanceFromWorkbook(layout.reader.read('source'),cfg,rangeRoster,{rosterId:'r'}).observations[0].complete,true);
});

test('range metadata is bounded and malformed or overlapping formula/merge ranges fail closed',t=>{
  const formula=ref=>'<row r="1"><c r="A1"><f t="array"'+(ref===null?'':' ref="'+ref+'"')+'>1</f><v>1</v></c></row>';
  const bodies=[...['A1:IV10000','B1:A1','A0:A1','A1:A10001','A1:XFD1','B1:B2',null].map(ref=>'<sheetData>'+formula(ref)+'</sheetData>'),
    '<sheetData>'+formula('A1:A3')+'<row r="2"><c r="A2"><f t="dataTable" ref="A2:A4" r1="B1"/><v>1</v></c></row></sheetData>',
    '<sheetData/><mergeCells><mergeCell ref="A1:IV10000"/></mergeCells>',
    '<sheetData/><mergeCells><mergeCell ref="A1:B2"/><mergeCell ref="B2:C3"/></mergeCells>'];
  for(const body of bodies){const f=rangedXlsx(t,body);assert.throws(()=>f.reader.read('source'),/XLSX_READ_FAILED/);}
});

test('phonetic annotations stay outside shared and inline cell values and identity matching',t=>{
  const rich='<r><t>Synt</t></r><r><t>hetic</t></r><rPh sb="0" eb="9"><t> A</t></rPh><phoneticPr fontId="0"/>';
  for(const mode of ['shared','inline']){
    const name=mode==='shared'?'<c r="A2" t="s"><v>0</v></c>':'<c r="A2" t="inlineStr"><is>'+rich+'</is></c>';
    const f=rangedXlsx(t,'<sheetData>'+dailyHeader+'<row r="2">'+name+inlineCell('B2','7 A')+'<c r="C2"><v>8</v></c></row></sheetData>',mode==='shared'?'<si>'+rich+'</si>':null);
    const w=f.reader.read('source');assert.equal(w.sheets[0].rows[1].cells[0].value,'Synthetic');
    const cfg={sheets:[{sheetId:'1',blocks:[{header:1,first:2,last:2,classLabels:['Класс'],dateHeaders:[{column:3,date:'2026-11-02'}],complete:true,blankIsPresent:true,nIsAbsence:true}]}]};
    assert.equal(attendanceFromWorkbook(w,cfg,rangeRoster,{rosterId:'r'}).observations.length,0);
    const actual={versionId:'r',entries:[{name:'Synthetic',class:'7 A',studentId:'actual'}]};
    assert.equal(attendanceFromWorkbook(w,cfg,actual,{rosterId:'r'}).observations[0].studentId,'actual');
    const before=f.writer.read('copy');f.writer.writeCells('copy',[{sheetId:'1',row:2,column:3,value:1}],before.version);
    assert.deepEqual(f.writer.read('copy').sheets[0].rows[1].cells[0],before.sheets[0].rows[1].cells[0]);
  }
});
