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

-- ================================================================ Part 2: proof of what each client signed (#111)
-- One row per document each time a client signs: which document, its version, a SHA-256 fingerprint of its exact
-- text, the name they typed, and the database's own clock. Clients can add their own rows; nobody can change or
-- delete any row, so it holds up as evidence of what was agreed and when.
create table if not exists public.signatures (
  id bigserial primary key,
  client uuid not null default auth.uid(),
  doc text not null check (length(doc) between 1 and 40),
  version text check (version is null or length(version) <= 40),
  sha256 text check (sha256 is null or sha256 ~ '^[0-9a-f]{64}$'),
  typed_name text check (typed_name is null or length(typed_name) <= 200),
  user_agent text check (user_agent is null or length(user_agent) <= 400),
  signed_at timestamptz not null default now()
);
create index if not exists signatures_client on public.signatures (client, id desc);
alter table public.signatures enable row level security;
drop policy if exists "read own or staff signatures" on public.signatures;
create policy "read own or staff signatures" on public.signatures for select to authenticated using (client = auth.uid() or public.is_admin());
drop policy if exists "clients add own signatures" on public.signatures;
create policy "clients add own signatures" on public.signatures for insert to authenticated with check (client = auth.uid());
-- the time and the signer come from the database, not the phone
create or replace function public.signatures_stamp() returns trigger
language plpgsql security definer set search_path = public as $$
begin new.client := auth.uid(); new.signed_at := now(); return new; end $$;
drop trigger if exists signatures_stamp on public.signatures;
create trigger signatures_stamp before insert on public.signatures for each row execute function public.signatures_stamp();

-- ================================================================ Part 3: legal holds (#111)
-- When a lawsuit, investigation or regulator request is expected, staff put the client on hold. While it's on, the
-- database refuses to delete their account or data, even by accident or on a deletion request. Holds are never
-- deleted; they're released with a note, and both steps go in the audit log.
create table if not exists public.legal_holds (
  id bigserial primary key,
  client uuid not null,
  reason text not null check (length(reason) between 1 and 1000),
  placed_by_email text,
  placed_at timestamptz not null default now(),
  released_at timestamptz,
  release_note text check (release_note is null or length(release_note) <= 1000)
);
create index if not exists legal_holds_client on public.legal_holds (client) where released_at is null;
alter table public.legal_holds enable row level security;
drop policy if exists "staff read holds" on public.legal_holds;
create policy "staff read holds" on public.legal_holds for select to authenticated using (public.is_admin());
drop policy if exists "staff place holds" on public.legal_holds;
create policy "staff place holds" on public.legal_holds for insert to authenticated with check (public.is_admin());
drop policy if exists "staff release holds" on public.legal_holds;
create policy "staff release holds" on public.legal_holds for update to authenticated using (public.is_admin()) with check (public.is_admin());

create or replace function public.legal_holds_stamp() returns trigger
language plpgsql security definer set search_path = public as $$
declare who text := (select email from public.profiles where id = auth.uid());
begin
  if tg_op = 'INSERT' then
    new.placed_by_email := who; new.placed_at := now(); new.released_at := null; new.release_note := null;
    insert into public.audit (actor, actor_email, action, target, detail) values (auth.uid(), who, 'legal hold placed', new.client::text, left(new.reason, 200));
  else
    -- only releasing is allowed: the client, reason and who placed it never change, and a release can't be undone
    if new.client <> old.client or new.reason <> old.reason or old.released_at is not null then raise exception 'A legal hold can only be released once, with a note.'; end if;
    new.placed_by_email := old.placed_by_email; new.placed_at := old.placed_at; new.released_at := now();
    insert into public.audit (actor, actor_email, action, target, detail) values (auth.uid(), who, 'legal hold released', new.client::text, left(coalesce(new.release_note, ''), 200));
  end if;
  return new;
end $$;
drop trigger if exists legal_holds_stamp on public.legal_holds;
create trigger legal_holds_stamp before insert or update on public.legal_holds for each row execute function public.legal_holds_stamp();

-- refuse to delete anything of a client who is on hold
create or replace function public.on_hold(uid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.legal_holds h where h.client = uid and h.released_at is null);
$$;
create or replace function public.block_profile_delete_on_hold() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if public.on_hold(old.id) then raise exception 'This client is on a legal hold. Release the hold in Admin before deleting anything.'; end if;
  return old;
end $$;
create or replace function public.block_data_delete_on_hold() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if public.on_hold(old.user_id) then raise exception 'This client is on a legal hold. Release the hold in Admin before deleting anything.'; end if;
  return old;
end $$;
drop trigger if exists profiles_hold on public.profiles;
create trigger profiles_hold before delete on public.profiles for each row execute function public.block_profile_delete_on_hold();
drop trigger if exists client_data_hold on public.client_data;
create trigger client_data_hold before delete on public.client_data for each row execute function public.block_data_delete_on_hold();

-- permissions for parts 2 and 3
grant select, insert on public.signatures to authenticated;
grant select, insert, update on public.legal_holds to authenticated;
grant usage, select on sequence public.signatures_id_seq, public.legal_holds_id_seq to authenticated;
grant all on public.signatures, public.legal_holds to service_role;
grant usage, select on sequence public.signatures_id_seq, public.legal_holds_id_seq to service_role;
revoke all on public.signatures, public.legal_holds from anon;
revoke update, delete on public.signatures from authenticated;
revoke delete on public.legal_holds from authenticated;
revoke all on function public.on_hold(uuid) from public, anon, authenticated;   -- only the delete guards use it
