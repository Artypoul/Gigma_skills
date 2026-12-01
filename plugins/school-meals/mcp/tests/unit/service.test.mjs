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
test("commit binds approval, plan and retry key to trusted context",async()=>{
  const {calls,service}=make({versionId:source,version:1,status:"approved",rows:2,unresolved:0});
  await service.commit({importId:source,approvalId:actor,planHash:digest,idempotencyKey:"retry_1"});
  assert.deepEqual(calls[0].params,[school,actor,source,digest,actor,"retry_1"]);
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
