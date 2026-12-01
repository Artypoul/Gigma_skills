-- Physical provider targets must have exactly one owner across schools.
-- If an older sandbox contains duplicates, fail migration for explicit repair.
CREATE UNIQUE INDEX export_target_physical_identity ON export_targets(provider,file_id);
CREATE INDEX forbidden_target_physical_identity ON forbidden_targets(provider,file_id);
