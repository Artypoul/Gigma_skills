CREATE TABLE journal_issues(school_id TEXT NOT NULL, journal_id TEXT NOT NULL, row_key TEXT NOT NULL, day TEXT NOT NULL, code TEXT NOT NULL, PRIMARY KEY(school_id,journal_id,row_key,day,code), FOREIGN KEY(school_id,journal_id,row_key,day) REFERENCES journal_cells(school_id,journal_id,row_key,day)) STRICT;
CREATE TRIGGER immutable_journal_issues_update BEFORE UPDATE ON journal_issues BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
CREATE TRIGGER immutable_journal_issues_delete BEFORE DELETE ON journal_issues BEGIN SELECT RAISE(ABORT,'IMMUTABLE_HISTORY'); END;
