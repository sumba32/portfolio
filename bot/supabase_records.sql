-- Ballastline: records the firm must keep (Admin). Part 1: private staff notes on each client (Admin -> Clients -> a client -> Private notes).
-- Paste ALL of this into Supabase -> SQL Editor -> New query -> Run. Safe to run again.
-- Run AFTER supabase_cloud_upgrade.sql (it uses public.is_admin() and public.audit from there).
-- Notes are kept like the complaints log: staff can add and read them, nobody can edit or delete them,
-- and clients can never see them. Advisers must keep business records for years (SEC Rule 204-2), so
-- the database itself refuses changes instead of trusting the app.

create table if not exists public.client_notes (
  id bigserial primary key,
  client uuid not null,   -- no link to the account on purpose: the note stays even if the account is closed
  note text not null check (length(note) between 1 and 4000),
  author uuid default auth.uid(),
  author_email text,
  at timestamptz not null default now()
);
create index if not exists client_notes_client on public.client_notes (client, id desc);
alter table public.client_notes enable row level security;

drop policy if exists "staff read notes" on public.client_notes;
create policy "staff read notes" on public.client_notes for select to authenticated using (public.is_admin());
drop policy if exists "staff add notes" on public.client_notes;
create policy "staff add notes" on public.client_notes for insert to authenticated with check (public.is_admin());
-- no update or delete policy: a note can't be changed or removed afterwards

-- who wrote it comes from the database, not the app, and every note goes in the audit log
create or replace function public.client_notes_stamp() returns trigger
language plpgsql security definer set search_path = public as $$
declare who text := (select email from public.profiles where id = auth.uid());
begin
  new.author := auth.uid(); new.author_email := who; new.at := now();
  insert into public.audit (actor, actor_email, action, target, detail) values (auth.uid(), who, 'note added', new.client::text, left(new.note, 200));
  return new;
end $$;
drop trigger if exists client_notes_stamp on public.client_notes;
create trigger client_notes_stamp before insert on public.client_notes for each row execute function public.client_notes_stamp();

-- permissions (row-level security above still decides WHICH rows)
grant select, insert on public.client_notes to authenticated;
grant usage, select on sequence public.client_notes_id_seq to authenticated;
grant all on public.client_notes to service_role;
grant usage, select on sequence public.client_notes_id_seq to service_role;
revoke all on public.client_notes from anon;
revoke update, delete on public.client_notes from authenticated;
