-- First forward migration. Synthetic sandbox only; no production grants.
BEGIN;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE SCHEMA school_meals;
SET LOCAL search_path = school_meals, public, pg_catalog;

CREATE TABLE schools (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  synthetic_only boolean NOT NULL DEFAULT true CHECK (synthetic_only)
);
CREATE TABLE school_roles (
  school_id uuid NOT NULL REFERENCES schools(id),
  actor_id uuid NOT NULL,
  role text NOT NULL CHECK (role IN ('operator','approver','reader')),
  PRIMARY KEY (school_id,actor_id,role)
);
CREATE TABLE academic_years (
  school_id uuid NOT NULL REFERENCES schools(id),
  id uuid NOT NULL DEFAULT gen_random_uuid(),
  valid_days daterange NOT NULL CHECK (NOT isempty(valid_days) AND NOT lower_inf(valid_days) AND NOT upper_inf(valid_days)),
  PRIMARY KEY (school_id,id),
  EXCLUDE USING gist (school_id WITH =, valid_days WITH &&)
);
CREATE TABLE benefit_categories (
  school_id uuid NOT NULL REFERENCES schools(id), id uuid NOT NULL DEFAULT gen_random_uuid(),
  code text NOT NULL CHECK (length(code)>0), PRIMARY KEY(school_id,id), UNIQUE(school_id,code)
);
CREATE TABLE meal_types (
  school_id uuid NOT NULL REFERENCES schools(id), id uuid NOT NULL DEFAULT gen_random_uuid(),
  code text NOT NULL CHECK (length(code)>0), PRIMARY KEY(school_id,id), UNIQUE(school_id,code)
);
CREATE TABLE classes (
  school_id uuid NOT NULL, academic_year_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(),
  normalized_name text NOT NULL CHECK(length(normalized_name)>0), display_name text NOT NULL,
  PRIMARY KEY(school_id,id), UNIQUE(school_id,academic_year_id,id),
  UNIQUE(school_id,academic_year_id,normalized_name),
  FOREIGN KEY(school_id,academic_year_id) REFERENCES academic_years(school_id,id)
);
CREATE TABLE students (
  school_id uuid NOT NULL REFERENCES schools(id), id uuid NOT NULL DEFAULT gen_random_uuid(),
  full_name_original text NOT NULL, full_name_normalized text NOT NULL CHECK(length(full_name_normalized)>0),
  PRIMARY KEY(school_id,id)
);
CREATE INDEX student_name_candidates ON students(school_id,full_name_normalized);
CREATE TABLE student_external_ids (
  school_id uuid NOT NULL, namespace text NOT NULL CHECK(length(namespace)>0),
  external_id text NOT NULL CHECK(length(external_id)>0), student_id uuid NOT NULL,
  PRIMARY KEY(school_id,namespace,external_id),
  FOREIGN KEY(school_id,student_id) REFERENCES students(school_id,id)
);

-- Registered by the trusted synthetic fixture loader, not by MCP. Inventory
-- comes from independent physical enumeration; rows come from classification.
-- Both are retained with legacy cells/raw data for future template work.
CREATE TABLE source_versions (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(),
  academic_year_id uuid NOT NULL, category_id uuid NOT NULL, meal_type_id uuid NOT NULL,
  valid_days daterange NOT NULL CHECK (NOT isempty(valid_days) AND NOT lower_inf(valid_days) AND NOT upper_inf(valid_days)),
  source_key text NOT NULL CHECK(length(source_key)>0), source_version text NOT NULL CHECK(length(source_version)>0),
  inventory text[] NOT NULL CHECK(cardinality(inventory) BETWEEN 1 AND 10000),
  raw_rows jsonb NOT NULL CHECK(jsonb_typeof(raw_rows)='array' AND jsonb_array_length(raw_rows)<=10000 AND octet_length(raw_rows::text)<=16777216),
  observed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,id), UNIQUE(school_id,source_key,source_version),
  FOREIGN KEY(school_id,academic_year_id) REFERENCES academic_years(school_id,id),
  FOREIGN KEY(school_id,category_id) REFERENCES benefit_categories(school_id,id),
  FOREIGN KEY(school_id,meal_type_id) REFERENCES meal_types(school_id,id)
);
CREATE TABLE source_access (
  school_id uuid NOT NULL, source_id uuid NOT NULL, actor_id uuid NOT NULL,
  PRIMARY KEY(school_id,source_id,actor_id),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id)
);
CREATE FUNCTION reject_source_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'IMMUTABLE_SOURCE'; END $$;
CREATE TRIGGER immutable_synthetic_source BEFORE UPDATE OR DELETE ON source_versions
FOR EACH ROW EXECUTE FUNCTION reject_source_change();

CREATE TABLE evidence (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), source_id uuid NOT NULL,
  row_key text NOT NULL, PRIMARY KEY(school_id,id), UNIQUE(school_id,source_id,row_key),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id)
);
CREATE TABLE class_memberships (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), student_id uuid NOT NULL,
  academic_year_id uuid NOT NULL, class_id uuid NOT NULL, valid_days daterange NOT NULL,
  evidence_id uuid NOT NULL, PRIMARY KEY(school_id,id),
  CHECK(NOT isempty(valid_days) AND NOT lower_inf(valid_days) AND NOT upper_inf(valid_days)),
  FOREIGN KEY(school_id,student_id) REFERENCES students(school_id,id),
  FOREIGN KEY(school_id,academic_year_id,class_id) REFERENCES classes(school_id,academic_year_id,id),
  FOREIGN KEY(school_id,evidence_id) REFERENCES evidence(school_id,id),
  EXCLUDE USING gist(school_id WITH =,student_id WITH =,valid_days WITH &&)
);
CREATE TABLE entitlements (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), student_id uuid NOT NULL,
  category_id uuid NOT NULL, meal_type_id uuid NOT NULL, valid_days daterange NOT NULL,
  evidence_id uuid NOT NULL, PRIMARY KEY(school_id,id),
  CHECK(NOT isempty(valid_days) AND NOT lower_inf(valid_days) AND NOT upper_inf(valid_days)),
  FOREIGN KEY(school_id,student_id) REFERENCES students(school_id,id),
  FOREIGN KEY(school_id,category_id) REFERENCES benefit_categories(school_id,id),
  FOREIGN KEY(school_id,meal_type_id) REFERENCES meal_types(school_id,id),
  FOREIGN KEY(school_id,evidence_id) REFERENCES evidence(school_id,id),
  EXCLUDE USING gist(school_id WITH =,student_id WITH =,category_id WITH =,meal_type_id WITH =,valid_days WITH &&)
);
CREATE TABLE roster_versions (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), source_id uuid NOT NULL,
  academic_year_id uuid NOT NULL, category_id uuid NOT NULL, meal_type_id uuid NOT NULL,
  valid_days daterange NOT NULL, version_no integer NOT NULL CHECK(version_no>0),
  status text NOT NULL CHECK(status IN ('approved','partial')),
  approved_by uuid NOT NULL, approved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,id), UNIQUE(school_id,source_id),
  UNIQUE(school_id,academic_year_id,category_id,meal_type_id,version_no),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id),
  FOREIGN KEY(school_id,academic_year_id) REFERENCES academic_years(school_id,id),
  FOREIGN KEY(school_id,category_id) REFERENCES benefit_categories(school_id,id),
  FOREIGN KEY(school_id,meal_type_id) REFERENCES meal_types(school_id,id)
);
CREATE TABLE roster_entries (
  school_id uuid NOT NULL, version_id uuid NOT NULL, row_key text NOT NULL,
  position integer NOT NULL CHECK(position>0), raw_name text, raw_class text,
  student_id uuid, class_id uuid, evidence_id uuid NOT NULL, issue text,
  PRIMARY KEY(school_id,version_id,row_key), UNIQUE(school_id,version_id,position),
  UNIQUE(school_id,version_id,student_id),
  CHECK((issue IS NULL AND student_id IS NOT NULL AND class_id IS NOT NULL)
     OR (issue IS NOT NULL AND student_id IS NULL AND class_id IS NULL)),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id),
  FOREIGN KEY(school_id,student_id) REFERENCES students(school_id,id),
  FOREIGN KEY(school_id,class_id) REFERENCES classes(school_id,id),
  FOREIGN KEY(school_id,evidence_id) REFERENCES evidence(school_id,id)
);
CREATE TABLE roster_imports (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), source_id uuid NOT NULL,
  operator_id uuid NOT NULL, base_version integer NOT NULL CHECK(base_version>=0),
  plan_hash text NOT NULL CHECK(plan_hash ~ '^[0-9a-f]{64}
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id)
);
CREATE TABLE roster_approvals (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), import_id uuid NOT NULL,
  approver_id uuid NOT NULL, plan_hash text NOT NULL CHECK(plan_hash ~ '^[0-9a-f]{64}
  consumed_at timestamptz, PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id)
);
CREATE TABLE roster_receipts (
  school_id uuid NOT NULL, actor_id uuid NOT NULL, idempotency_key text NOT NULL CHECK(idempotency_key ~ '^[A-Za-z0-9_-]{1,128}
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(btrim(regexp_replace(normalize(p,NFC), '[[:space:]]+', ' ', 'g'))), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 -- Pin the base revision and identity candidates to the same serialized view.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY ord) INTO actual FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS x(r,ord);
 IF actual IS NULL OR actual IS DISTINCT FROM s.inventory
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR jsonb_typeof(r->'rowKey') IS DISTINCT FROM 'string'
        OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL OR jsonb_typeof(r->'name') IS DISTINCT FROM 'string'
       OR jsonb_typeof(r->'class') IS DISTINCT FROM 'string' THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION read_staged_roster(p_school uuid,p_actor uuid,p_import uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $
DECLARE i roster_imports%ROWTYPE;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 IF i.operator_id<>p_actor THEN PERFORM require_role(p_school,p_actor,ARRAY['approver']); END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 RETURN jsonb_build_object('planHash',i.plan_hash,'entries',i.staged_rows);
END $;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- Keep the approved plan and version immutable in the synthetic runtime.
CREATE FUNCTION reject_snapshot_change() RETURNS trigger LANGUAGE plpgsql AS $
BEGIN RAISE EXCEPTION 'IMMUTABLE_SNAPSHOT'; END $;
CREATE TRIGGER immutable_staged_roster BEFORE UPDATE OR DELETE ON roster_imports
FOR EACH ROW EXECUTE FUNCTION reject_snapshot_change();
CREATE TRIGGER immutable_roster_version BEFORE UPDATE OR DELETE ON roster_versions
FOR EACH ROW EXECUTE FUNCTION reject_snapshot_change();
CREATE TRIGGER immutable_roster_entry BEFORE UPDATE OR DELETE ON roster_entries
FOR EACH ROW EXECUTE FUNCTION reject_snapshot_change();
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
), staged_rows jsonb NOT NULL CHECK(jsonb_typeof(staged_rows)='array'),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id)
);
CREATE TABLE roster_approvals (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), import_id uuid NOT NULL,
  approver_id uuid NOT NULL, plan_hash text NOT NULL, expires_at timestamptz NOT NULL,
  consumed_at timestamptz, PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id)
);
CREATE TABLE roster_receipts (
  school_id uuid NOT NULL, actor_id uuid NOT NULL, idempotency_key text NOT NULL,
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(regexp_replace(btrim(normalize(p,NFC)), '[[:space:]]+', ' ', 'g')), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY r->>'rowKey') INTO actual FROM jsonb_array_elements(s.raw_rows) r;
 IF actual IS NULL OR actual IS DISTINCT FROM ARRAY(SELECT x FROM unnest(s.inventory) x ORDER BY x)
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
), expires_at timestamptz NOT NULL,
  consumed_at timestamptz, PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id)
);
CREATE TABLE roster_receipts (
  school_id uuid NOT NULL, actor_id uuid NOT NULL, idempotency_key text NOT NULL,
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(regexp_replace(btrim(normalize(p,NFC)), '[[:space:]]+', ' ', 'g')), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY r->>'rowKey') INTO actual FROM jsonb_array_elements(s.raw_rows) r;
 IF actual IS NULL OR actual IS DISTINCT FROM ARRAY(SELECT x FROM unnest(s.inventory) x ORDER BY x)
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
), staged_rows jsonb NOT NULL CHECK(jsonb_typeof(staged_rows)='array'),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id)
);
CREATE TABLE roster_approvals (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), import_id uuid NOT NULL,
  approver_id uuid NOT NULL, plan_hash text NOT NULL, expires_at timestamptz NOT NULL,
  consumed_at timestamptz, PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id)
);
CREATE TABLE roster_receipts (
  school_id uuid NOT NULL, actor_id uuid NOT NULL, idempotency_key text NOT NULL,
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(regexp_replace(btrim(normalize(p,NFC)), '[[:space:]]+', ' ', 'g')), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY r->>'rowKey') INTO actual FROM jsonb_array_elements(s.raw_rows) r;
 IF actual IS NULL OR actual IS DISTINCT FROM ARRAY(SELECT x FROM unnest(s.inventory) x ORDER BY x)
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
),
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(regexp_replace(btrim(normalize(p,NFC)), '[[:space:]]+', ' ', 'g')), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY r->>'rowKey') INTO actual FROM jsonb_array_elements(s.raw_rows) r;
 IF actual IS NULL OR actual IS DISTINCT FROM ARRAY(SELECT x FROM unnest(s.inventory) x ORDER BY x)
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
), staged_rows jsonb NOT NULL CHECK(jsonb_typeof(staged_rows)='array'),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id)
);
CREATE TABLE roster_approvals (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), import_id uuid NOT NULL,
  approver_id uuid NOT NULL, plan_hash text NOT NULL, expires_at timestamptz NOT NULL,
  consumed_at timestamptz, PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id)
);
CREATE TABLE roster_receipts (
  school_id uuid NOT NULL, actor_id uuid NOT NULL, idempotency_key text NOT NULL,
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(regexp_replace(btrim(normalize(p,NFC)), '[[:space:]]+', ' ', 'g')), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY r->>'rowKey') INTO actual FROM jsonb_array_elements(s.raw_rows) r;
 IF actual IS NULL OR actual IS DISTINCT FROM ARRAY(SELECT x FROM unnest(s.inventory) x ORDER BY x)
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
), expires_at timestamptz NOT NULL,
  consumed_at timestamptz, PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id)
);
CREATE TABLE roster_receipts (
  school_id uuid NOT NULL, actor_id uuid NOT NULL, idempotency_key text NOT NULL,
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(regexp_replace(btrim(normalize(p,NFC)), '[[:space:]]+', ' ', 'g')), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY r->>'rowKey') INTO actual FROM jsonb_array_elements(s.raw_rows) r;
 IF actual IS NULL OR actual IS DISTINCT FROM ARRAY(SELECT x FROM unnest(s.inventory) x ORDER BY x)
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
), staged_rows jsonb NOT NULL CHECK(jsonb_typeof(staged_rows)='array'),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,source_id) REFERENCES source_versions(school_id,id)
);
CREATE TABLE roster_approvals (
  school_id uuid NOT NULL, id uuid NOT NULL DEFAULT gen_random_uuid(), import_id uuid NOT NULL,
  approver_id uuid NOT NULL, plan_hash text NOT NULL, expires_at timestamptz NOT NULL,
  consumed_at timestamptz, PRIMARY KEY(school_id,id),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id)
);
CREATE TABLE roster_receipts (
  school_id uuid NOT NULL, actor_id uuid NOT NULL, idempotency_key text NOT NULL,
  import_id uuid NOT NULL, approval_id uuid NOT NULL, plan_hash text NOT NULL, version_id uuid NOT NULL,
  PRIMARY KEY(school_id,actor_id,idempotency_key),
  FOREIGN KEY(school_id,import_id) REFERENCES roster_imports(school_id,id),
  FOREIGN KEY(school_id,approval_id) REFERENCES roster_approvals(school_id,id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);
CREATE TABLE roster_audit (
  school_id uuid NOT NULL, version_id uuid NOT NULL, actor_id uuid NOT NULL,
  action text NOT NULL CHECK(action='commit_roster'), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(school_id,version_id),
  FOREIGN KEY(school_id,version_id) REFERENCES roster_versions(school_id,id)
);

CREATE FUNCTION normalized(p text) RETURNS text LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,school_meals AS $$
  SELECT nullif(translate(lower(regexp_replace(btrim(normalize(p,NFC)), '[[:space:]]+', ' ', 'g')), 'ё', 'е'),'')
$$;
CREATE FUNCTION require_role(p_school uuid,p_actor uuid,p_roles text[]) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM schools s JOIN school_roles a ON a.school_id=s.id
   WHERE s.id=p_school AND s.synthetic_only AND a.actor_id=p_actor AND a.role=ANY(p_roles))
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION require_source(p_school uuid,p_actor uuid,p_source uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM source_access WHERE school_id=p_school AND actor_id=p_actor AND source_id=p_source)
 THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
END $$;
CREATE FUNCTION latest_version(s source_versions) RETURNS integer LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT coalesce(max(v.version_no),0) FROM roster_versions v
 WHERE v.school_id=s.school_id AND v.academic_year_id=s.academic_year_id
   AND v.category_id=s.category_id AND v.meal_type_id=s.meal_type_id
$$;
CREATE FUNCTION receipt(p_school uuid,p_version uuid) RETURNS jsonb LANGUAGE sql STABLE
SET search_path=pg_catalog,school_meals AS $$
 SELECT jsonb_build_object('versionId',v.id,'version',v.version_no,'status',v.status,
   'rows',count(e.row_key),'unresolved',count(e.issue))
 FROM roster_versions v LEFT JOIN roster_entries e ON e.school_id=v.school_id AND e.version_id=v.id
 WHERE v.school_id=p_school AND v.id=p_version GROUP BY v.school_id,v.id
$$;

-- Server-side classification of a trusted synthetic source snapshot. It never
-- accepts an invented evidence string, inferred date range or a model row list.
CREATE FUNCTION prepare_roster(p_school uuid,p_actor uuid,p_source uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE s source_versions%ROWTYPE; yr daterange; actual text[]; staged jsonb;
  base_no integer; h text; import_id uuid; existing uuid; summary jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 PERFORM require_source(p_school,p_actor,p_source);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=p_source;
 SELECT valid_days INTO STRICT yr FROM academic_years WHERE school_id=p_school AND id=s.academic_year_id;
 IF NOT (s.valid_days <@ yr) THEN RAISE EXCEPTION 'SOURCE_OUTSIDE_ACADEMIC_YEAR'; END IF;
 SELECT id INTO existing FROM roster_versions WHERE school_id=p_school AND source_id=p_source;
 IF existing IS NOT NULL THEN RETURN jsonb_build_object('status','committed','versionId',existing); END IF;
 SELECT array_agg(r->>'rowKey' ORDER BY r->>'rowKey') INTO actual FROM jsonb_array_elements(s.raw_rows) r;
 IF actual IS NULL OR actual IS DISTINCT FROM ARRAY(SELECT x FROM unnest(s.inventory) x ORDER BY x)
   OR cardinality(actual)<>(SELECT count(DISTINCT x) FROM unnest(actual) x)
   OR EXISTS(SELECT 1 FROM unnest(actual) x WHERE x IS NULL OR btrim(x)='')
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(s.raw_rows) r WHERE
        jsonb_typeof(r) IS DISTINCT FROM 'object' OR (r->>'kind') IS NULL OR r->>'kind' NOT IN ('student','service'))
 THEN RAISE EXCEPTION 'INCOMPLETE_SOURCE_INVENTORY'; END IF;
 -- Source array order is the physical reading order, not an arbitrary supplied position.
 WITH raw AS (
   SELECT r,ord::integer AS pos,normalized(r->>'name') AS nm,normalized(r->>'class') AS cls,
     nullif(btrim(r->>'namespace'),'') AS ns,nullif(btrim(r->>'externalId'),'') AS ext
   FROM jsonb_array_elements(s.raw_rows) WITH ORDINALITY AS a(r,ord) WHERE r->>'kind'='student'
 ), candidates AS (
   SELECT raw.*,x.student_id AS known_id,
      count(*) OVER(PARTITION BY ns,ext) AS external_count,
      count(*) OVER(PARTITION BY nm) AS name_count
   FROM raw LEFT JOIN student_external_ids x ON x.school_id=p_school AND x.namespace=raw.ns AND x.external_id=raw.ext
 ), matches AS (
   SELECT candidates.*,count(*) OVER(PARTITION BY known_id) AS known_count
   FROM candidates
 ), classified AS (
   SELECT *, CASE
     WHEN nm IS NULL OR cls IS NULL THEN 'MISSING_NAME_OR_CLASS'
     WHEN (ns IS NULL)<>(ext IS NULL) THEN 'INCOMPLETE_EXTERNAL_ID'
     WHEN ext IS NOT NULL AND external_count>1 THEN 'DUPLICATE_EXTERNAL_ID'
     WHEN known_id IS NOT NULL AND known_count>1 THEN 'DUPLICATE_STUDENT'
     WHEN known_id IS NULL AND (ext IS NULL AND name_count>1 OR EXISTS(
       SELECT 1 FROM students st WHERE st.school_id=p_school AND st.full_name_normalized=nm))
       THEN 'IDENTITY_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM class_memberships cm JOIN classes c ON c.school_id=cm.school_id AND c.id=cm.class_id
       WHERE cm.school_id=p_school AND cm.student_id=known_id AND cm.valid_days && s.valid_days
         AND NOT(cm.valid_days @> s.valid_days AND c.academic_year_id=s.academic_year_id AND c.normalized_name=cls))
       THEN 'MEMBERSHIP_REVIEW_REQUIRED'
     WHEN known_id IS NOT NULL AND EXISTS(
       SELECT 1 FROM entitlements e WHERE e.school_id=p_school AND e.student_id=known_id
         AND e.category_id=s.category_id AND e.meal_type_id=s.meal_type_id AND e.valid_days && s.valid_days
         AND NOT(e.valid_days @> s.valid_days)) THEN 'ENTITLEMENT_REVIEW_REQUIRED'
     ELSE NULL END AS issue FROM matches
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',r->>'rowKey','position',pos,'rawName',r->>'name',
  'rawClass',r->>'class','name',nm,'class',cls,'namespace',ns,'externalId',ext,'knownId',known_id,'issue',issue)
  ORDER BY pos),'[]'::jsonb) INTO staged FROM classified;
 IF jsonb_array_length(staged)=0 THEN RAISE EXCEPTION 'EMPTY_ROSTER'; END IF;
 base_no:=latest_version(s);
 h:=encode(sha256(convert_to(jsonb_build_object('source',s.id,'base',base_no,'rows',staged)::text,'UTF8')),'hex');
 INSERT INTO roster_imports(school_id,source_id,operator_id,base_version,plan_hash,staged_rows)
 VALUES(p_school,p_source,p_actor,base_no,h,staged) RETURNING id INTO import_id;
 SELECT coalesce(jsonb_object_agg(issue,n),'{}'::jsonb) INTO summary
 FROM (SELECT r->>'issue' AS issue,count(*) AS n FROM jsonb_array_elements(staged) r
  WHERE r->>'issue' IS NOT NULL GROUP BY r->>'issue') q;
 RETURN jsonb_build_object('status','staged','importId',import_id,'planHash',h,'rows',jsonb_array_length(staged),
   'unresolved',(SELECT count(*) FROM jsonb_array_elements(staged) r WHERE r->>'issue' IS NOT NULL),'issues',summary);
END $$;

CREATE FUNCTION approve_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; aid uuid;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['approver']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 IF i.operator_id=p_actor THEN RAISE EXCEPTION 'SEPARATE_APPROVER_REQUIRED'; END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 INSERT INTO roster_approvals(school_id,import_id,approver_id,plan_hash,expires_at)
 VALUES(p_school,p_import,p_actor,p_hash,clock_timestamp()+interval '15 minutes') RETURNING id INTO aid;
 RETURN jsonb_build_object('approvalId',aid);
END $$;

CREATE FUNCTION commit_roster(p_school uuid,p_actor uuid,p_import uuid,p_hash text,p_approval uuid,p_key text)
RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,school_meals AS $$
DECLARE i roster_imports%ROWTYPE; a roster_approvals%ROWTYPE; old roster_receipts%ROWTYPE;
 s source_versions%ROWTYPE; vid uuid; eid uuid; sid uuid; cid uuid; r jsonb; issue text; n integer;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 IF p_key IS NULL OR p_key !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_IDEMPOTENCY_KEY'; END IF;
 -- One synthetic school is the concurrency boundary; recheck all mutable
 -- preconditions after acquiring the lock. No network calls in this transaction.
 PERFORM 1 FROM schools WHERE id=p_school FOR UPDATE;
 PERFORM require_role(p_school,p_actor,ARRAY['operator']);
 SELECT * INTO i FROM roster_imports WHERE school_id=p_school AND id=p_import AND operator_id=p_actor;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,i.source_id);
 SELECT * INTO old FROM roster_receipts WHERE school_id=p_school AND actor_id=p_actor AND idempotency_key=p_key;
 IF FOUND THEN
   IF old.import_id IS DISTINCT FROM p_import OR old.plan_hash IS DISTINCT FROM p_hash
      OR old.approval_id IS DISTINCT FROM p_approval THEN RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT'; END IF;
   RETURN receipt(p_school,old.version_id);
 END IF;
 IF i.plan_hash IS DISTINCT FROM p_hash THEN RAISE EXCEPTION 'PLAN_HASH_MISMATCH'; END IF;
 SELECT * INTO a FROM roster_approvals WHERE school_id=p_school AND id=p_approval AND import_id=p_import FOR UPDATE;
 IF NOT FOUND OR a.plan_hash IS DISTINCT FROM p_hash OR a.consumed_at IS NOT NULL
    OR a.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'APPROVAL_REQUIRED'; END IF;
 PERFORM require_role(p_school,a.approver_id,ARRAY['approver']);
 PERFORM require_source(p_school,a.approver_id,i.source_id);
 SELECT * INTO STRICT s FROM source_versions WHERE school_id=p_school AND id=i.source_id;
 n:=latest_version(s);
 IF n<>i.base_version THEN RAISE EXCEPTION 'STALE_PLAN'; END IF;
 IF EXISTS(SELECT 1 FROM roster_versions WHERE school_id=p_school AND source_id=s.id)
 THEN RAISE EXCEPTION 'SOURCE_ALREADY_COMMITTED'; END IF;
 -- Membership/name candidates can change through a different category while
 -- this scope's base stays unchanged; conservatively reject changed identities.
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   IF r->>'issue' IS NOT NULL THEN CONTINUE; END IF;
   sid:=NULL;
   SELECT student_id INTO sid FROM student_external_ids WHERE school_id=p_school
     AND namespace=r->>'namespace' AND external_id=r->>'externalId';
   IF sid IS DISTINCT FROM (r->>'knownId')::uuid OR
     (sid IS NULL AND EXISTS(SELECT 1 FROM students WHERE school_id=p_school AND full_name_normalized=r->>'name'))
   THEN RAISE EXCEPTION 'STALE_IDENTITY'; END IF;
 END LOOP;
 INSERT INTO roster_versions(school_id,source_id,academic_year_id,category_id,meal_type_id,valid_days,
    version_no,status,approved_by)
 VALUES(p_school,s.id,s.academic_year_id,s.category_id,s.meal_type_id,s.valid_days,n+1,
   CASE WHEN EXISTS(SELECT 1 FROM jsonb_array_elements(i.staged_rows) q WHERE q->>'issue' IS NOT NULL)
      THEN 'partial' ELSE 'approved' END,a.approver_id) RETURNING id INTO vid;
 FOR r IN SELECT value FROM jsonb_array_elements(i.staged_rows) LOOP
   sid:=NULL; cid:=NULL; issue:=r->>'issue';
   INSERT INTO evidence(school_id,source_id,row_key) VALUES(p_school,s.id,r->>'rowKey') RETURNING id INTO eid;
   IF issue IS NULL THEN
     sid:=(r->>'knownId')::uuid;
     IF sid IS NULL THEN
       INSERT INTO students(school_id,full_name_original,full_name_normalized)
       VALUES(p_school,r->>'rawName',r->>'name') RETURNING id INTO sid;
       IF r->>'externalId' IS NOT NULL THEN
         INSERT INTO student_external_ids(school_id,namespace,external_id,student_id)
         VALUES(p_school,r->>'namespace',r->>'externalId',sid);
       END IF;
     END IF;
     INSERT INTO classes(school_id,academic_year_id,normalized_name,display_name)
     VALUES(p_school,s.academic_year_id,r->>'class',r->>'rawClass')
     ON CONFLICT(school_id,academic_year_id,normalized_name) DO NOTHING;
     SELECT id INTO STRICT cid FROM classes WHERE school_id=p_school AND academic_year_id=s.academic_year_id
       AND normalized_name=r->>'class';
     IF NOT EXISTS(SELECT 1 FROM class_memberships WHERE school_id=p_school AND student_id=sid
       AND class_id=cid AND valid_days @> s.valid_days) THEN
       INSERT INTO class_memberships(school_id,student_id,academic_year_id,class_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.academic_year_id,cid,s.valid_days,eid);
     END IF;
     IF NOT EXISTS(SELECT 1 FROM entitlements WHERE school_id=p_school AND student_id=sid
       AND category_id=s.category_id AND meal_type_id=s.meal_type_id AND valid_days @> s.valid_days) THEN
       INSERT INTO entitlements(school_id,student_id,category_id,meal_type_id,valid_days,evidence_id)
       VALUES(p_school,sid,s.category_id,s.meal_type_id,s.valid_days,eid);
     END IF;
   END IF;
   INSERT INTO roster_entries(school_id,version_id,row_key,position,raw_name,raw_class,student_id,class_id,evidence_id,issue)
   VALUES(p_school,vid,r->>'rowKey',(r->>'position')::integer,r->>'rawName',r->>'rawClass',sid,cid,eid,issue);
 END LOOP;
 UPDATE roster_approvals SET consumed_at=clock_timestamp() WHERE school_id=p_school AND id=p_approval;
 INSERT INTO roster_receipts VALUES(p_school,p_actor,p_key,p_import,p_approval,p_hash,vid);
 INSERT INTO roster_audit(school_id,version_id,actor_id,action) VALUES(p_school,vid,p_actor,'commit_roster');
 RETURN receipt(p_school,vid);
END $$;
CREATE FUNCTION read_roster(p_school uuid,p_actor uuid,p_version uuid) RETURNS jsonb LANGUAGE plpgsql
SET search_path=pg_catalog,school_meals AS $$
DECLARE source_id_found uuid; details jsonb;
BEGIN
 PERFORM require_role(p_school,p_actor,ARRAY['operator','approver','reader']);
 SELECT source_id INTO source_id_found FROM roster_versions WHERE school_id=p_school AND id=p_version;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED'; END IF;
 PERFORM require_source(p_school,p_actor,source_id_found);
 SELECT coalesce(jsonb_agg(jsonb_build_object('rowKey',row_key,'position',position,'rawName',raw_name,
    'rawClass',raw_class,'studentId',student_id,'issue',issue) ORDER BY position),'[]'::jsonb)
 INTO details FROM roster_entries WHERE school_id=p_school AND version_id=p_version;
 RETURN receipt(p_school,p_version)||jsonb_build_object('entries',details);
END $$;
-- These are internal invoker-rights functions. No PUBLIC grants; production
-- database role separation and credential management are a separate gate.
REVOKE ALL ON SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA school_meals FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA school_meals FROM PUBLIC;
COMMIT;
