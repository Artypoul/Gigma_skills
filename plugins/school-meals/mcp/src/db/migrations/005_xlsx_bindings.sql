-- Canonical local file identities are global to this database, not per school.
-- IDs and canonical paths cannot be reused for another source/copy role.
CREATE TABLE xlsx_file_bindings(file_id TEXT PRIMARY KEY NOT NULL,path_hash TEXT NOT NULL UNIQUE CHECK(length(path_hash)=64),kind TEXT NOT NULL CHECK(kind IN('source','copy'))) STRICT;
CREATE TRIGGER immutable_xlsx_file_bindings_update BEFORE UPDATE ON xlsx_file_bindings BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
CREATE TRIGGER immutable_xlsx_file_bindings_delete BEFORE DELETE ON xlsx_file_bindings BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
