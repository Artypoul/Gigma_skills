-- Run only against an empty disposable PostgreSQL database after migration 001.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path=school_meals,public,pg_catalog;
DO $$
DECLARE s uuid:=gen_random_uuid(); other_school uuid:=gen_random_uuid();
 operator uuid:=gen_random_uuid(); approver uuid:=gen_random_uuid(); reader uuid:=gen_random_uuid();
 yr uuid:=gen_random_uuid(); category uuid:=gen_random_uuid(); meal uuid:=gen_random_uuid();
 src uuid:=gen_random_uuid(); broken uuid:=gen_random_uuid(); changed uuid:=gen_random_uuid();
 duplicate_src uuid:=gen_random_uuid(); second_src uuid:=gen_random_uuid();
 p jsonb; a jsonb; result jsonb; snapshot jsonb; stale jsonb; stale_approval jsonb;
 vid uuid; sid uuid; n integer;
BEGIN
 INSERT INTO schools(id,name) VALUES(s,'Synthetic school'),(other_school,'Other synthetic school');
 INSERT INTO school_roles VALUES(s,operator,'operator'),(s,approver,'approver'),(s,reader,'reader'),
   (other_school,operator,'operator');
 INSERT INTO academic_years VALUES(s,yr,'[2026-09-01,2027-07-01)'::daterange);
 INSERT INTO benefit_categories VALUES(s,category,'synthetic-benefit');
 INSERT INTO meal_types VALUES(s,meal,'synthetic-lunch');
 INSERT INTO source_versions(school_id,id,academic_year_id,category_id,meal_type_id,valid_days,source_key,source_version,inventory,raw_rows)
 VALUES
 (s,src,yr,category,meal,'[2026-11-01,2026-12-01)','source','v1',
  ARRAY['sheet:1','sheet:2','sheet:3','sheet:4'],
  '[{"rowKey":"sheet:1","kind":"service"},{"rowKey":"sheet:2","kind":"student","name":"Synthetic Alpha","class":"7 A","namespace":"test","externalId":"alpha","legacy":{"day1":"N"}},{"rowKey":"sheet:3","kind":"service"},{"rowKey":"sheet:4","kind":"student","name":"Synthetic Beta","class":"7 B","namespace":"test","externalId":"beta"}]'),
 (s,broken,yr,category,meal,'[2026-11-01,2026-12-01)','broken','v1',
  ARRAY['sheet:1','sheet:2'],'[{"rowKey":"sheet:1","kind":"student","name":"Missing block","class":"7 A"}]'),
 (s,changed,yr,category,meal,'[2026-12-01,2027-01-01)','source','v2',
  ARRAY['sheet:1'],'[{"rowKey":"sheet:1","kind":"student","name":"Synthetic Alpha","class":"7 C","namespace":"test","externalId":"alpha"}]'),
 (s,second_src,yr,category,meal,'[2026-12-01,2027-01-01)','racing','v1',
  ARRAY['sheet:1'],'[{"rowKey":"sheet:1","kind":"student","name":"Synthetic Gamma","class":"8 A","namespace":"test","externalId":"gamma"}]'),
 (s,duplicate_src,yr,category,meal,'[2027-01-01,2027-02-01)','duplicate','v1',
  ARRAY['sheet:1','sheet:2','sheet:3'],
  '[{"rowKey":"sheet:1","kind":"student","name":"Same Name","class":"7 A","namespace":"test","externalId":"dupe"},{"rowKey":"sheet:2","kind":"student","name":"Same Name","class":"7 A","namespace":"test","externalId":"dupe"},{"rowKey":"sheet:3","kind":"student","name":"Synthetic Delta","class":"8 A","namespace":"test","externalId":"delta"}]');
 INSERT INTO source_access(school_id,source_id,actor_id)
 SELECT s,v.id,x FROM source_versions v CROSS JOIN unnest(ARRAY[operator,approver]) x WHERE v.school_id=s;
 INSERT INTO source_access VALUES(s,src,reader);

 BEGIN PERFORM prepare_roster(other_school,operator,src); RAISE EXCEPTION 'expected denial';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'ACCESS_DENIED' THEN RAISE; END IF; END;
 BEGIN PERFORM prepare_roster(s,reader,src); RAISE EXCEPTION 'expected denial';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'ACCESS_DENIED' THEN RAISE; END IF; END;
 BEGIN PERFORM prepare_roster(s,operator,broken); RAISE EXCEPTION 'expected coverage failure';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'INCOMPLETE_SOURCE_INVENTORY' THEN RAISE; END IF; END;
 p:=prepare_roster(s,operator,src);
 IF p->>'status'<>'staged' OR (p->>'rows')::int<>2 OR (p->>'unresolved')::int<>0 THEN RAISE EXCEPTION 'bad initial preview: %',p; END IF;
 IF EXISTS(SELECT 1 FROM students WHERE school_id=s) THEN RAISE EXCEPTION 'preview mutated registry'; END IF;
 BEGIN PERFORM commit_roster(s,operator,(p->>'importId')::uuid,p->>'planHash',gen_random_uuid(),'no_approval'); RAISE EXCEPTION 'expected approval failure';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'APPROVAL_REQUIRED' THEN RAISE; END IF; END;
 a:=approve_roster(s,approver,(p->>'importId')::uuid,p->>'planHash');
 result:=commit_roster(s,operator,(p->>'importId')::uuid,p->>'planHash',(a->>'approvalId')::uuid,'initial');
 vid:=(result->>'versionId')::uuid;
 IF result->>'status'<>'approved' OR (result->>'rows')::int<>2 THEN RAISE EXCEPTION 'bad receipt'; END IF;
 snapshot:=read_roster(s,reader,vid);
 IF snapshot->'entries'->0->>'rowKey'<>'sheet:2' OR snapshot->'entries'->1->>'rowKey'<>'sheet:4'
 THEN RAISE EXCEPTION 'source order lost'; END IF;
 sid:=(snapshot->'entries'->0->>'studentId')::uuid;
 IF result IS DISTINCT FROM commit_roster(s,operator,(p->>'importId')::uuid,p->>'planHash',(a->>'approvalId')::uuid,'initial')
 THEN RAISE EXCEPTION 'idempotent retry differs'; END IF;
 BEGIN PERFORM commit_roster(s,operator,(p->>'importId')::uuid,repeat('0',64),(a->>'approvalId')::uuid,'initial');
 RAISE EXCEPTION 'expected conflict'; EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'IDEMPOTENCY_CONFLICT' THEN RAISE; END IF; END;
 IF prepare_roster(s,operator,src)->>'versionId'<>vid::text THEN RAISE EXCEPTION 'source retry differs'; END IF;
 SELECT count(*) INTO n FROM students WHERE school_id=s;
 IF n<>2 THEN RAISE EXCEPTION 'duplicate students'; END IF;
 IF (SELECT count(*) FROM roster_audit WHERE school_id=s)<>1 THEN RAISE EXCEPTION 'duplicate audit'; END IF;

 stale:=prepare_roster(s,operator,second_src);
 stale_approval:=approve_roster(s,approver,(stale->>'importId')::uuid,stale->>'planHash');
 p:=prepare_roster(s,operator,changed);
 a:=approve_roster(s,approver,(p->>'importId')::uuid,p->>'planHash');
 result:=commit_roster(s,operator,(p->>'importId')::uuid,p->>'planHash',(a->>'approvalId')::uuid,'changed');
 IF (read_roster(s,operator,(result->>'versionId')::uuid)->'entries'->0->>'studentId')::uuid<>sid
 THEN RAISE EXCEPTION 'student identity changed'; END IF;
 IF read_roster(s,reader,vid) IS DISTINCT FROM snapshot THEN RAISE EXCEPTION 'history mutated'; END IF;
 IF (SELECT count(*) FROM class_memberships WHERE school_id=s AND student_id=sid)<>2 THEN RAISE EXCEPTION 'class history missing'; END IF;
 BEGIN PERFORM commit_roster(s,operator,(stale->>'importId')::uuid,stale->>'planHash',(stale_approval->>'approvalId')::uuid,'stale');
 RAISE EXCEPTION 'expected stale'; EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'STALE_PLAN' THEN RAISE; END IF; END;

 p:=prepare_roster(s,operator,duplicate_src);
 IF (p->>'unresolved')::int<>2 THEN RAISE EXCEPTION 'duplicate identities not flagged'; END IF;
 a:=approve_roster(s,approver,(p->>'importId')::uuid,p->>'planHash');
 result:=commit_roster(s,operator,(p->>'importId')::uuid,p->>'planHash',(a->>'approvalId')::uuid,'duplicate');
 IF result->>'status'<>'partial' OR (result->>'rows')::int<>3 OR (result->>'unresolved')::int<>2
 THEN RAISE EXCEPTION 'partial roster was silently completed'; END IF;
 BEGIN PERFORM read_roster(s,reader,(result->>'versionId')::uuid); RAISE EXCEPTION 'expected file ACL denial';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'ACCESS_DENIED' THEN RAISE; END IF; END;
 IF EXISTS(SELECT 1 FROM students WHERE school_id=s AND full_name_normalized='same name') THEN RAISE EXCEPTION 'ambiguous identity persisted'; END IF;
 IF (SELECT count(*) FROM roster_versions WHERE school_id=s)<>3 THEN RAISE EXCEPTION 'unexpected versions'; END IF;
END $$;
ROLLBACK;
