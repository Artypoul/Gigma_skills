-- Immutable actor-scoped technical drafts. No approved business records changed.
CREATE TABLE folder_scans(
 school_id TEXT NOT NULL REFERENCES schools(id), actor_id TEXT NOT NULL,
 id TEXT NOT NULL, root_id TEXT NOT NULL, root_hash TEXT NOT NULL,
 manifest_hash TEXT NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)),
 PRIMARY KEY(school_id,actor_id,id)
) STRICT;
CREATE TABLE folder_selections(
 school_id TEXT NOT NULL, actor_id TEXT NOT NULL, id TEXT NOT NULL,
 scan_id TEXT NOT NULL, roster_id TEXT NOT NULL, selection_hash TEXT NOT NULL,
 payload TEXT NOT NULL CHECK(json_valid(payload)),
 PRIMARY KEY(school_id,actor_id,id),
 FOREIGN KEY(school_id,actor_id,scan_id) REFERENCES folder_scans(school_id,actor_id,id),
 FOREIGN KEY(school_id,roster_id) REFERENCES rosters(school_id,id)
) STRICT;
CREATE TRIGGER immutable_folder_scans_update BEFORE UPDATE ON folder_scans BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
CREATE TRIGGER immutable_folder_scans_delete BEFORE DELETE ON folder_scans BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
CREATE TRIGGER immutable_folder_selections_update BEFORE UPDATE ON folder_selections BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
CREATE TRIGGER immutable_folder_selections_delete BEFORE DELETE ON folder_selections BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
