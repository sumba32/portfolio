-- Ballastline: waitlist for real-money accounts (issue #49).
-- Paste ALL of this into Supabase -> SQL Editor -> New query -> Run. Safe to run again.
-- Run AFTER supabase_cloud_upgrade.sql (it uses public.is_admin() from there).
--
-- Anyone (signed in or not) can ADD their email. Only staff with a two-step sign-in can SEE or REMOVE entries.
-- Nobody is emailed automatically; emailing the list is the owners' decision.

create table if not exists public.waitlist (
  id bigserial primary key,
  email text not null check (char_length(email) between 5 and 200 and email ~* '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'),
  name text check (name is null or char_length(name) <= 80),
  created_at timestamptz not null default now()
);
-- one entry per email (any capitalization); a second try just gets "duplicate", which the page treats as success
create unique index if not exists waitlist_email_once on public.waitlist (lower(email));

alter table public.waitlist enable row level security;
drop policy if exists "anyone can join the waitlist" on public.waitlist;
create policy "anyone can join the waitlist" on public.waitlist for insert to anon, authenticated with check (true);
drop policy if exists "admins read the waitlist" on public.waitlist;
create policy "admins read the waitlist" on public.waitlist for select to authenticated using (public.is_admin());
drop policy if exists "admins remove from the waitlist" on public.waitlist;
create policy "admins remove from the waitlist" on public.waitlist for delete to authenticated using (public.is_admin());
-- no update policy: entries can't be edited

-- this project doesn't give new tables to the app automatically, so grant exactly what the policies above allow
grant insert on public.waitlist to anon, authenticated;
grant select, delete on public.waitlist to authenticated;
grant usage on sequence public.waitlist_id_seq to anon, authenticated;
