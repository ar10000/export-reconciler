-- AUD-01, AUD-02: every write is audited by trigger; audit_log cannot be changed.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(9);

-- Empty data: a fresh database has an empty audit log, and wiping it is still refused.
-- (Row triggers do not fire on zero rows; the truncate guard is per statement, so it does.)
select is((select count(*) from audit_log), 0::bigint, 'audit_log starts empty');
select throws_ok(
  'truncate audit_log', 'P0001', 'audit_log is append-only',
  'truncate is rejected even when audit_log is empty'
);

insert into notes (body) values ('first note');

select is(
  (select count(*) from audit_log where table_name = 'notes' and action = 'INSERT'),
  1::bigint, 'insert on notes is audited'
);

update notes set pinned = true;
select ok(
  (select old_row ->> 'pinned' = 'false' and new_row ->> 'pinned' = 'true'
     from audit_log where table_name = 'notes' and action = 'UPDATE'),
  'update on notes is audited with old and new rows'
);

delete from notes;
select is(
  (select count(*) from audit_log where table_name = 'notes' and action = 'DELETE'),
  1::bigint, 'delete on notes is audited'
);


-- The log itself refuses every change.
select throws_ok(
  'update audit_log set actor = ''someone''', 'P0001', 'audit_log is append-only',
  'update on audit_log is rejected'
);
select throws_ok(
  'delete from audit_log', 'P0001', 'audit_log is append-only',
  'delete on audit_log is rejected'
);
select throws_ok(
  'truncate audit_log', 'P0001', 'audit_log is append-only',
  'truncate on audit_log is rejected'
);
select is((select count(*) from audit_log), 3::bigint, 'audit_log still holds all three rows');

select * from finish();
rollback;
