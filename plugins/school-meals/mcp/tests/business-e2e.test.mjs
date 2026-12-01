import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, readFileSync, realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { createSyntheticHost } from '../src/host.mjs';
import { executeAdmin } from '../src/admin.mjs';
import { registerSyntheticCopy } from '../src/exports/service.mjs';

// Real synthetic OOXML, no dependency on Excel or any private school file.
const pythonCode=`
import sys,json,zipfile,xml.etree.ElementTree as ET
ns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
ET.register_namespace("",ns)
def t(name): return "{"+ns+"}"+name
rows=json.loads(sys.argv[2])
root=ET.Element(t("worksheet"))
ET.SubElement(root,t("dimension"),{"ref":"A1:"+chr(64+len(rows[0]))+str(len(rows))})
data=ET.SubElement(root,t("sheetData"))
for i,values in enumerate(rows,1):
    r=ET.SubElement(data,t("row"),{"r":str(i)})
    for j,value in enumerate(values,1):
        if value is None: continue
        c=ET.SubElement(r,t("c"),{"r":chr(64+j)+str(i)})
        if isinstance(value,str):
            c.set("t","inlineStr")
            ET.SubElement(ET.SubElement(c,t("is")),t("t")).text=value
        else: ET.SubElement(c,t("v")).text=str(value)
with zipfile.ZipFile(sys.argv[1],"w",zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml","<Types/>")
    z.writestr("xl/workbook.xml",'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets><sheet name="Test" sheetId="1" r:id="rId1"/></sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels",'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="'+rel+'/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/worksheets/sheet1.xml",ET.tostring(root,encoding="utf-8"))
`;
test('actual XLSX business flow: roster, two classes, independent cafeteria control, anchored copy and restart',async t=>{
  const python=realpathSync(process.env.SCHOOL_MEALS_TEST_PYTHON),dir=mkdtempSync(join(tmpdir(),'school-business-'));
  const paths=Object.fromEntries(['roster','class-a','class-b','copy'].map(id=>[id,join(dir,id+'.xlsx')]));
  const make=(id,rows)=>{
    const x=spawnSync(python,['-c',pythonCode,paths[id],JSON.stringify(rows)],{encoding:'utf8'});
    assert.equal(x.status,0,x.stderr);
  };
  const dates=['2026-11-02','2026-11-03','2026-11-04'];
  make('roster',[['ФИО','Класс','ID'],['Synthetic One','7 A','a'],['Synthetic Two','7 B','b']]);
  make('class-a',[['ФИО','ID',...dates],['Synthetic One','a',2,null,8]]);
  make('class-b',[['ФИО','ID',...dates],['Synthetic Two','b',null,5,null]]);
  make('copy',[['ФИО','Класс',...dates,'Пропусков','Посетил'],['Synthetic One','7 A',null,null,null,null,null],['Synthetic Two','7 B',null,null,null,null,null],['Отчёт',null,null,null,null,null,null]]);
  const originals=['roster','class-a','class-b'].map(id=>[id,readFileSync(paths[id])]);
  const actors=['operator','approver'],config={syntheticOnly:true,database:join(dir,'school.sqlite'),school:'school',xlsx:{pythonExecutable:python,sources:originals.map(([id])=>({id,path:paths[id]})),copies:[{id:'copy',path:paths.copy}]}};
  let operator,approver;
  t.after(()=>{operator?.db.close();approver?.db.close();rmSync(dir,{recursive:true,force:true});});
  approver=createSyntheticHost({...config,actor:'approver'});
  await executeAdmin(approver,'init',{actors:[{actor:'operator',role:'operator'},{actor:'approver',role:'approver'}],year:'year',start:'2026-09-01',end:'2027-06-30'});
  operator=createSyntheticHost({...config,actor:'operator'});
  const commit=async source=>{
    const p=operator.store.prepare(source);
    const a=await executeAdmin(approver,'approve-import',{importId:p.importId,planHash:p.planHash});
    return operator.store.commit({...p,...a,idempotencyKey:'test_'+p.importId});
  };
  const rosterMapping={sheets:[{sheetId:'1',blocks:[{header:1,first:2,last:3,classLabels:['Класс'],externalIdLabels:['ID'],externalIdNamespace:'test'}]}]};
  const rosterSource=await executeAdmin(operator,'register-roster',{fileId:'roster',mappingVersion:'v1',mapping:rosterMapping,scope:{year:'year',category:'benefit',mealType:'lunch',start:'2026-11-01',end:'2026-11-30'},actors});
  const roster=await commit(rosterSource.sourceVersionId);
  assert.equal(roster.status,'approved');assert.equal(roster.rows,2);
  const scope={rosterId:roster.versionId,start:dates[0],end:dates[2],attendanceDrivesMeal:true,attendanceRuleRef:'confirmed',calendar:roster.entries.flatMap(e=>dates.map(date=>({rowKey:e.rowKey,date,eligible:true,ref:e.rowKey+'/'+date}))),control:{scope:{roster:roster.versionId,start:dates[0],end:dates[2],category:'benefit',mealType:'lunch',unit:'meal-per-student-date'},value:3,ref:'independent cafeteria'}};
  const files=['class-a','class-b'].map((fileId,i)=>({fileId,mappingVersion:'v1',mapping:{sheets:[{sheetId:'1',blocks:[{header:1,first:2,last:2,className:i===0?'7 A':'7 B',externalIdLabels:['ID'],externalIdNamespace:'test',dateHeaders:dates.map((date,j)=>({date,column:j+3})),complete:true,blankIsPresent:true,nIsAbsence:true}]}]}}));
  const captured=await executeAdmin(operator,'register-month-batch',{files,scope,actors});
  const retry=await executeAdmin(operator,'register-month-batch',{files:[...files].reverse(),scope,actors});
  assert.equal(retry.sourceVersionId,captured.sourceVersionId);
  const journal=await commit(captured.sourceVersionId);
  assert.equal(journal.status,'reconciled');assert.equal(journal.report.totals.absences,3);assert.equal(journal.report.totals.meals,3);
  assert.equal(operator.store.listRosters().rows[0].versionId,roster.versionId);
  assert.equal(operator.store.listJournals(roster.versionId).rows[0].versionId,journal.versionId);
  const template=dates.map((date,i)=>({kind:'date-header',sheetId:'1',row:1,column:i+3,date}));
  for(const [i,e] of roster.entries.entries()){
    const row=i+2,rowKey=e.rowKey;
    template.push({kind:'student-name',sheetId:'1',row,column:1,rowKey},{kind:'student-class',sheetId:'1',row,column:2,rowKey});
    for(const [j,date] of dates.entries())template.push({kind:'daily',sheetId:'1',row,column:j+3,date,rowKey,headerRow:1});
    template.push({kind:'student',sheetId:'1',row,column:6,rowKey,metric:'absences'},{kind:'student',sheetId:'1',row,column:7,rowKey,metric:'visits'});
  }
  template.push({kind:'report',sheetId:'1',row:4,column:2});
  assert.throws(()=>registerSyntheticCopy(approver.db,{school:'school',provider:'xlsx',fileId:'class-a',template,actors,copyOnly:true}),/TARGET_FORBIDDEN/);
  const target=await executeAdmin(approver,'register-copy',{fileId:'copy',template,actors});
  const plan=await operator.exports.prepare(journal.versionId,target.targetId);
  const approval=await executeAdmin(approver,'approve-export',{planId:plan.planId,planHash:plan.planHash});
  const receipt=await operator.exports.apply({...plan,...approval,idempotencyKey:'e2e_export'});
  assert.equal(receipt.status,'verified',JSON.stringify(receipt));assert.equal(receipt.journalStatus,'reconciled');
  const after=operator.copyProvider.read('copy').sheets[0].rows;
  assert.deepEqual(after[1].cells.slice(2,7).map(c=>c.value),[1,null,1,2,1]);
  assert.deepEqual(after[2].cells.slice(2,7).map(c=>c.value),[null,1,null,1,2]);
  assert.equal(JSON.parse(after[3].cells[1].value).totals.meals,3);
  for(const [id,bytes] of originals)assert.deepEqual(readFileSync(paths[id]),bytes);
  operator.db.close();operator=createSyntheticHost({...config,actor:'operator'});
  assert.deepEqual(operator.store.readJournal(journal.versionId),journal);
  assert.deepEqual(await operator.exports.apply({...plan,...approval,idempotencyKey:'e2e_export'}),receipt);
});

test('large real XLSX: manual roster, multi-cell report, capacity rejection and exact readback',async t=>{
  const python=realpathSync(process.env.SCHOOL_MEALS_TEST_PYTHON),dir=mkdtempSync(join(tmpdir(),'school-large-'));
  const paths=Object.fromEntries(['donor','small','large'].map(id=>[id,join(dir,id+'.xlsx')]));
  const make=(id,rows)=>{
    const x=spawnSync(python,['-c',pythonCode,paths[id],JSON.stringify(rows)],{encoding:'utf8'});
    assert.equal(x.status,0,x.stderr);
  };
  const n=120,dates=['2026-11-02','2026-11-03','2026-11-04'];
  const students=Array.from({length:n},(_,i)=>({name:'Synthetic '+(i+1),class:'7 A',namespace:'test',externalId:String(i+1)}));
  make('donor',[['ФИО','ID',...dates],...students.map(s=>[s.name,s.externalId,1,null,8])]);
  const copyRows=[['ФИО','Класс',...dates,'Пропусков','Посетил'],...students.map(s=>[s.name,s.class,null,null,null,null,null]),['Отчёт',null,null,null,null,null,null]];
  make('small',copyRows);make('large',copyRows);
  const original=readFileSync(paths.donor),smallOriginal=readFileSync(paths.small),actors=['operator','approver'];
  const config={syntheticOnly:true,database:join(dir,'school.sqlite'),school:'school',xlsx:{pythonExecutable:python,sources:[{id:'donor',path:paths.donor}],copies:['small','large'].map(id=>({id,path:paths[id]}))}};
  let operator,approver;
  t.after(()=>{operator?.db.close();approver?.db.close();rmSync(dir,{recursive:true,force:true});});
  approver=createSyntheticHost({...config,actor:'approver'});
  await executeAdmin(approver,'init',{actors:[{actor:'operator',role:'operator'},{actor:'approver',role:'approver'}],year:'year',start:'2026-09-01',end:'2027-06-30'});
  operator=createSyntheticHost({...config,actor:'operator'});
  const commit=async source=>{
    const p=operator.store.prepare(source);
    const a=await executeAdmin(approver,'approve-import',{importId:p.importId,planHash:p.planHash});
    return operator.store.commit({...p,...a,idempotencyKey:'test_'+p.importId});
  };
  const r=await executeAdmin(operator,'register-roster-list',{sourceKey:'synthetic-list',sourceRef:'trusted synthetic',scope:{year:'year',category:'benefit',mealType:'lunch',start:'2026-11-01',end:'2026-11-30'},students,actors});
  const roster=await commit(r.sourceVersionId);
  assert.equal(roster.rows,n);
  const scope={rosterId:roster.versionId,start:dates[0],end:dates[2],attendanceDrivesMeal:true,attendanceRuleRef:'confirmed',calendar:roster.entries.flatMap(e=>dates.map(date=>({rowKey:e.rowKey,date,eligible:true,ref:e.rowKey+'/'+date}))),control:{scope:{roster:roster.versionId,start:dates[0],end:dates[2],category:'benefit',mealType:'lunch',unit:'meal-per-student-date'},value:n,ref:'independent cafeteria'}};
  const source=await executeAdmin(operator,'register-month',{fileId:'donor',mappingVersion:'v1',mapping:{sheets:[{sheetId:'1',blocks:[{header:1,first:2,last:n+1,className:'7 A',externalIdLabels:['ID'],externalIdNamespace:'test',dateHeaders:dates.map((date,j)=>({date,column:j+3})),complete:true,blankIsPresent:true,nIsAbsence:true}]}]},scope,actors});
  const journal=await commit(source.sourceVersionId);
  assert.equal(journal.status,'reconciled');assert.equal(journal.report.totals.absences,2*n);assert.equal(journal.report.totals.meals,n);
  assert.ok(JSON.stringify(journal.report).length>30000);
  const template=dates.map((date,i)=>({kind:'date-header',sheetId:'1',row:1,column:i+3,date}));
  for(const [i,e] of roster.entries.entries()){
    const row=i+2,rowKey=e.rowKey;
    template.push({kind:'student-name',sheetId:'1',row,column:1,rowKey},{kind:'student-class',sheetId:'1',row,column:2,rowKey});
    for(const [j,date] of dates.entries())template.push({kind:'daily',sheetId:'1',row,column:j+3,date,rowKey,headerRow:1});
    template.push({kind:'student',sheetId:'1',row,column:6,rowKey,metric:'absences'},{kind:'student',sheetId:'1',row,column:7,rowKey,metric:'visits'});
  }
  const small=await executeAdmin(approver,'register-copy',{fileId:'small',template:[...template,{kind:'report',sheetId:'1',row:n+2,column:2}],actors});
  await assert.rejects(operator.exports.prepare(journal.versionId,small.targetId),/REPORT_CAPACITY_INSUFFICIENT/);
  assert.deepEqual(readFileSync(paths.small),smallOriginal);
  const large=await executeAdmin(approver,'register-copy',{fileId:'large',template:[...template,...Array.from({length:6},(_,i)=>({kind:'report',sheetId:'1',row:n+2,column:i+2,part:i+1}))],actors});
  const plan=await operator.exports.prepare(journal.versionId,large.targetId);
  const approval=await executeAdmin(approver,'approve-export',{planId:plan.planId,planHash:plan.planHash});
  const result=await operator.exports.apply({...plan,...approval,idempotencyKey:'large-report'});
  assert.equal(result.status,'verified',JSON.stringify(result));
  const rows=operator.copyProvider.read('large').sheets[0].rows,chunks=rows[n+1].cells.slice(1).map(c=>c.value??'');
  assert.ok(chunks.filter(Boolean).length>1);
  assert.ok(chunks.every(c=>c.length<=30000));
  assert.deepEqual(JSON.parse(chunks.join('')),journal.report);
  assert.deepEqual(readFileSync(paths.donor),original);
  assert.deepEqual(rows[1].cells.slice(2,7).map(c=>c.value),[1,null,1,2,1]);
});
