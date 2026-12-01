import {test} from "node:test";
import assert from "node:assert/strict";
import {SyntheticRosterService} from "../../src/roster/service.ts";
const school="10000000-0000-4000-8000-000000000001";
const actor="10000000-0000-4000-8000-000000000002";
const source="10000000-0000-4000-8000-000000000003";
const digest="a".repeat(64);
function make(value={status:"staged"}) {
  const calls=[];
  const db={async query(sql,params){calls.push({sql,params});return {rows:[{value}]};}};
  return {calls,service:new SyntheticRosterService(db,{actorId:actor,schoolId:school})};
}
test("host identity and exact source passed separately as SQL parameters",async()=>{
  const {calls,service}=make();
  await service.prepare(source);
  assert.deepEqual(calls,[{sql:"SELECT school_meals.prepare_roster($1,$2,$3) AS value",params:[school,actor,source]}]);
});
test("reject arbitrary input and malformed approval before database call",()=>{
  const {calls,service}=make();
  assert.throws(()=>service.prepare("file:///private.xlsx"),/INVALID_ID/);
  assert.throws(()=>service.commit({importId:source,approvalId:source,planHash:"forged",idempotencyKey:"x"}),/INVALID_PLAN_HASH/);
  assert.throws(()=>service.commit({importId:source,approvalId:source,planHash:digest,idempotencyKey:"bad key"}),/INVALID_IDEMPOTENCY_KEY/);
  assert.equal(calls.length,0);
});
function commitHarness(mutate) {
  const calls=[];
  const staged={planHash:digest,entries:[{rowKey:"sheet:2",position:2,rawName:"Synthetic Alpha",
    rawClass:"7 A",knownId:actor,issue:null}]};
  const receipt={versionId:source,version:1,status:"approved",rows:1,unresolved:0};
  const actual={...receipt,entries:[{rowKey:"sheet:2",position:2,rawName:"Synthetic Alpha",
    rawClass:"7 A",studentId:actor,issue:null}]};
  if(mutate) mutate(actual);
  const responses=[staged,receipt,actual];
  const db={async query(sql,params){calls.push({sql,params});return {rows:[{value:responses.shift()}]};}};
  return {calls,receipt,service:new SyntheticRosterService(db,{actorId:actor,schoolId:school})};
}
const request={importId:source,approvalId:actor,planHash:digest,idempotencyKey:"retry_1"};
test("commit binds approval and retry key, then independently reads persisted rows",async()=>{
  const {calls,service,receipt}=commitHarness();
  assert.deepEqual(await service.commit(request),receipt);
  assert.match(calls[0].sql,/read_staged_roster/);
  assert.deepEqual(calls[1].params,[school,actor,source,digest,actor,"retry_1"]);
  assert.match(calls[2].sql,/read_roster/);
  assert.deepEqual(calls[2].params,[school,actor,source]);
});
test("readback detects correct totals attached to the wrong physical row",async()=>{
  const {calls,service}=commitHarness(actual=>actual.entries[0].rowKey="sheet:3");
  await assert.rejects(service.commit(request),/COMMIT_READBACK_UNVERIFIED/);
  assert.equal(calls.filter(c=>c.sql.includes("commit_roster")).length,1);
});
test("readback detects the wrong known identity",async()=>{
  const {service}=commitHarness(actual=>actual.entries[0].studentId=source);
  await assert.rejects(service.commit(request),/COMMIT_READBACK_UNVERIFIED/);
});
test("read and approval use fixed functions, not arbitrary SQL",async()=>{
  const {calls,service}=make();
  await service.approve(source,digest);
  await service.read(source);
  assert.match(calls[0].sql,/approve_roster/);
  assert.match(calls[1].sql,/read_roster/);
  assert.deepEqual(calls[1].params,[school,actor,source]);
});
test("missing DB receipt cannot count as success",async()=>{
  const {service}=make(null);
  await assert.rejects(service.read(source),/INVALID_DATABASE_RECEIPT/);
});
