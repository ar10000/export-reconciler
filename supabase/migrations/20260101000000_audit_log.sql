-- Audit log and one example table. Rules: AUD-01, AUD-02 (docs/rules/core.yaml).
-- Every new table gets the audit trigger; supabase/tests/audit_every_table.test.sql fails otherwise.

-- Written only by trigger, never updated or deleted (AUD-01, AUD-02).
create table public.audit_log (
  id          bigint generated always as identity primary key,
  at          timestamptz not null default now(),
  table_name  text not null,
  row_id      text,
  action      text not null check (action in ('INSERT', 'UPDATE', 'DELETE')),
  actor       text not null default coalesce(current_setting('app.actor', true), current_user),
  old_row     jsonb,
  new_row     jsonb
);

create or replace function public.audit_reject_change() returns trigger
language plpgsql as $$
begin
  raise exception 'audit_log is append-only';
end;
$$;

create trigger audit_log_no_update before update or delete on public.audit_log
  for each row execute function public.audit_reject_change();
create trigger audit_log_no_truncate before truncate on public.audit_log
  for each statement execute function public.audit_reject_change();

create or replace function public.audit_record() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.audit_log (table_name, row_id, action, old_row, new_row)
  values (
    tg_table_name,
    coalesce(to_jsonb(new), to_jsonb(old)) ->> 'id',
    tg_op,
    case when tg_op in ('UPDATE', 'DELETE') then to_jsonb(old) end,
    case when tg_op in ('INSERT', 'UPDATE') then to_jsonb(new) end
  );
  return null;
end;
$$;

-- Example table: replace it with your own.
create table public.notes (
  id          bigint generated always as identity primary key,
  created_at  timestamptz not null default now(),
  body        text not null check (length(trim(body)) > 0),
  pinned      boolean not null default false
);

create trigger audit_notes after insert or update or delete on public.notes
  for each row execute function public.audit_record();

alter table public.audit_log enable row level security;
alter table public.notes     enable row level security;
