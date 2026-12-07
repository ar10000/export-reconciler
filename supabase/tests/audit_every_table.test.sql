-- AUD-01: every table in public has a row trigger that audits insert, update and delete.
-- The check reads tables from the catalog, so a new table without the trigger fails it.
begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(6);

-- Tables in a schema (other than audit_log) that lack a full audit trigger.
create function pg_temp.tables_missing_audit(s text) returns setof text
language sql as $$
  select c.relname::text
  from pg_class c
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = s and c.relkind in ('r', 'p') and c.relname <> 'audit_log'
    and not exists (
      select 1 from pg_trigger t
      where t.tgrelid = c.oid and not t.tgisinternal
        and t.tgfoid = 'public.audit_record'::regproc
        and t.tgtype & 1 = 1    -- for each row
        and t.tgtype & 4 = 4    -- insert
        and t.tgtype & 8 = 8    -- delete
        and t.tgtype & 16 = 16  -- update
    )
$$;

-- Coverage holds only if there is at least one table and none is missing the trigger.
-- A check that passes on no tables would pass on a broken migration, so empty is a failure.
create function pg_temp.audit_coverage_ok(s text) returns boolean
language sql as $$
  select exists (
           select 1 from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where n.nspname = s and c.relkind in ('r', 'p') and c.relname <> 'audit_log'
         )
     and not exists (select 1 from pg_temp.tables_missing_audit(s))
$$;

select is_empty(
  'select * from pg_temp.tables_missing_audit(''public'')',
  'every public table has the audit trigger'
);
select ok(pg_temp.audit_coverage_ok('public'), 'audit coverage holds on public');

-- Empty data: a schema with no tables must not count as covered.
create schema audit_check_empty;
select ok(not pg_temp.audit_coverage_ok('audit_check_empty'), 'a schema with no tables fails the check');

-- The check can fail: a table with no trigger, and one audited for inserts only.
create schema audit_check_broken;
create table audit_check_broken.untracked (id int primary key);
create table audit_check_broken.inserts_only (id int primary key);
create trigger a after insert on audit_check_broken.inserts_only
  for each row execute function public.audit_record();
select set_eq(
  'select * from pg_temp.tables_missing_audit(''audit_check_broken'')',
  array['untracked', 'inserts_only'],
  'tables without a full audit trigger are reported'
);

-- audit_log itself rejects update, delete (row) and truncate (statement).
select ok(
  exists (select 1 from pg_trigger
          where tgrelid = 'public.audit_log'::regclass
            and tgfoid = 'public.audit_reject_change'::regproc
            and tgtype & 8 = 8 and tgtype & 16 = 16),
  'audit_log has a trigger rejecting update and delete'
);
select ok(
  exists (select 1 from pg_trigger
          where tgrelid = 'public.audit_log'::regclass
            and tgfoid = 'public.audit_reject_change'::regproc
            and tgtype & 32 = 32),
  'audit_log has a trigger rejecting truncate'
);

select * from finish();
rollback;
