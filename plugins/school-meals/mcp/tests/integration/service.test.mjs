// Disposable DB only; psql is a test adapter, not production driver.
import {test} from "node:test";
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {randomUUID} from "node:crypto";
import {SyntheticRosterService} from "../../src/roster/service.ts";

function psql(sql,values=[]) {
  return new Promise((resolve,reject)=>{
    const args=["-X","-A","-t","-q","-v","ON_ERROR_STOP=1",
      ...values.flatMap((v,i)=>["-v","p"+(i+1)+"="+String(v)])];
    const child=spawn("psql",args,{stdio:["pipe","pipe","pipe"]});
    let stdout="",stderr="";
    child.stdout.setEncoding("utf8");child.stderr.setEncoding("utf8");
    child.stdout.on("data",c=>stdout+=c);child.stderr.on("data",c=>stderr+=c);
    child.on("error",reject);
    child.on("close",code=>code===0?resolve(stdout.trim()):reject(new Error(stderr.trim())));
    child.stdin.on("error",reject);
    child.stdin.end(sql.replace(/\$(\d+)/g,(_,n)=>":'p"+n+"'")+";\n");
  });
}
const db={async query(sql,values){return {rows:[{value:JSON.parse(await psql(sql,values))}]};}};
test("real DB: separate readback, concurrent commits, stale plan, retry, role denial",async()=>{
  const [school,actor,approver,year,category,meal,first,second]=Array.from({length:8},()=>randomUUID());
  await psql(
    "BEGIN; SET LOCAL search_path=school_meals,public,pg_catalog; "+
    "INSERT INTO schools(id,name) VALUES($1,'Synthetic integration'); "+
    "INSERT INTO school_roles VALUES($1,$2,'operator'),($1,$3,'approver'); "+
    "INSERT INTO academic_years VALUES($1,$4,'[2026-09-01,2027-07-01)'); "+
    "INSERT INTO benefit_categories VALUES($1,$5,'test'); "+
    "INSERT INTO meal_types VALUES($1,$6,'lunch'); "+
    "INSERT INTO source_versions(school_id,id,academic_year_id,category_id,meal_type_id,valid_days,source_key,source_version,inventory,raw_rows) "+
    "VALUES($1,$7,$4,$5,$6,'[2026-11-01,2026-12-01)','test-a','1',ARRAY['a:1'],"+
    "'[{\"rowKey\":\"a:1\",\"kind\":\"student\",\"name\":\"Synthetic A\",\"class\":\"7 A\",\"namespace\":\"test\",\"externalId\":\"a\"}]'),"+
    "($1,$8,$4,$5,$6,'[2026-11-01,2026-12-01)','test-b','1',ARRAY['b:1'],"+
    "'[{\"rowKey\":\"b:1\",\"kind\":\"student\",\"name\":\"Synthetic B\",\"class\":\"7 B\",\"namespace\":\"test\",\"externalId\":\"b\"}]'); "+
    "INSERT INTO source_access VALUES($1,$7,$2),($1,$7,$3),($1,$8,$2),($1,$8,$3); COMMIT",
    [school,actor,approver,year,category,meal,first,second]);
  const operator=new SyntheticRosterService(db,{actorId:actor,schoolId:school});
  const reviewer=new SyntheticRosterService(db,{actorId:approver,schoolId:school});
  const previews=await Promise.all([operator.prepare(first),operator.prepare(second)]);
  await assert.rejects(operator.approve(previews[0].importId,previews[0].planHash),/ACCESS_DENIED/);
  const approvals=await Promise.all(previews.map(p=>reviewer.approve(p.importId,p.planHash)));
  const requests=previews.map((p,i)=>({importId:p.importId,planHash:p.planHash,approvalId:approvals[i].approvalId,idempotencyKey:"race_"+i}));
  const outcomes=await Promise.allSettled(requests.map(r=>operator.commit(r)));
  const successes=outcomes.filter(r=>r.status==="fulfilled");
  const failures=outcomes.filter(r=>r.status==="rejected");
  assert.equal(successes.length,1,JSON.stringify(outcomes));
  assert.equal(failures.length,1);
  assert.match(String(failures[0].reason),/STALE_PLAN/);
  const winner=outcomes.findIndex(r=>r.status==="fulfilled");
  const receipt=successes[0].value;
  assert.equal(receipt.status,"approved");
  assert.deepEqual(await operator.commit(requests[winner]),receipt);
  const observed=await operator.read(receipt.versionId);
  assert.equal(observed.entries.length,1);
  assert.equal(observed.entries[0].rowKey,winner===0?"a:1":"b:1");
  assert.equal(await psql("SELECT count(*) FROM school_meals.roster_versions WHERE school_id=$1",[school]),"1");
  assert.equal(await psql("SELECT count(*) FROM school_meals.students WHERE school_id=$1",[school]),"1");
  assert.equal(await psql("SELECT count(*) FROM school_meals.roster_audit WHERE school_id=$1",[school]),"1");
});
