-- Stable registration order is local observation order, not document creation time.
-- Reconstruct legacy insertion order without changing any source or approved record.
CREATE TABLE source_registration_order(
 sequence INTEGER PRIMARY KEY AUTOINCREMENT, school_id TEXT NOT NULL, source_id TEXT NOT NULL,
 UNIQUE(school_id,source_id), FOREIGN KEY(school_id,source_id) REFERENCES sources(school_id,id)
) STRICT;
INSERT INTO source_registration_order(school_id,source_id)
 SELECT school_id,id FROM sources ORDER BY rowid;
CREATE TRIGGER source_registration_order_insert AFTER INSERT ON sources BEGIN
 INSERT INTO source_registration_order(school_id,source_id) VALUES(NEW.school_id,NEW.id);
END;
CREATE TRIGGER immutable_source_registration_order_update BEFORE UPDATE ON source_registration_order BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
CREATE TRIGGER immutable_source_registration_order_delete BEFORE DELETE ON source_registration_order BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
