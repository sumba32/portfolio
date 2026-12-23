-- Ellesmont: the passcode screen in front of the website (issue: see docs/HOW_IT_WORKS.md, "Website lock").
-- Runs by itself once its pull request is approved and merged. Safe to run again. Needs supabase_cloud_upgrade.sql.
--
-- This is a curtain, not a vault: the website's code is public, so a skilled visitor could look behind it.
-- Accounts and portfolios are protected by sign-in and row-level security, with or without the lock.
-- The passcode is stored only as a salted fingerprint, and nobody can read this table from the app.

create table if not exists public.site_lock (
  id boolean primary key default true check (id),
  locked boolean not null default false,
  version int not null default 1,          -- goes up with every new passcode, so old devices are asked again
  salt text not null default gen_random_uuid()::text,
  code_hash text,
  wrong int not null default 0,            -- wrong tries in the current minute, everyone together
  minute timestamptz not null default date_trunc('minute', now())
);
insert into public.site_lock (id) values (true) on conflict (id) do nothing;
alter table public.site_lock enable row level security;
revoke all on public.site_lock from public, anon, authenticated;      -- no policies on purpose: only the functions below

create or replace function public.site_code_hash(p_salt text, p_code text) returns text
language sql immutable set search_path = '' as
$$ select encode(sha256(convert_to(p_salt || lower(btrim(p_code)), 'UTF8')), 'hex') $$;
revoke all on function public.site_code_hash(text, text) from public, anon, authenticated;

-- 0 = open to everyone; any other number = locked, and which passcode it is
create or replace function public.site_lock_state() returns int
language sql stable security definer set search_path = '' as
$$ select coalesce((select case when locked and code_hash is not null then version else 0 end from public.site_lock where id), 0) $$;
revoke all on function public.site_lock_state() from public;
grant execute on function public.site_lock_state() to anon, authenticated;

-- the right passcode gives back the number above; 0 = wrong; -1 = too many wrong tries this minute
create or replace function public.open_site(p_code text) returns int
language plpgsql security definer set search_path = '' as $$
declare s public.site_lock;
begin
  select * into s from public.site_lock where id for update;
  if not found or not s.locked or s.code_hash is null then return 0; end if;
  if s.minute < date_trunc('minute', now()) then s.wrong := 0; end if;
  if s.wrong >= 40 then return -1; end if;
  if char_length(coalesce(p_code, '')) between 1 and 64 and public.site_code_hash(s.salt, p_code) = s.code_hash then return s.version; end if;
  update public.site_lock set wrong = s.wrong + 1, minute = date_trunc('minute', now()) where id;
  return 0;
end $$;
revoke all on function public.open_site(text) from public;
grant execute on function public.open_site(text) to anon, authenticated;

-- staff turn it on or off, or change the passcode (leave the passcode empty to keep the one there is)
create or replace function public.set_site_lock(p_locked boolean, p_code text default null) returns int
language plpgsql security definer set search_path = '' as $$
declare c text := nullif(btrim(coalesce(p_code, '')), '');
begin
  if public.is_admin() is not true then raise exception 'Only staff with their two-step code can do this.'; end if;
  if c is not null and char_length(c) not between 6 and 64 then raise exception 'Use 6 to 64 characters.'; end if;
  if c is not null then
    update public.site_lock set salt = gen_random_uuid()::text, version = version + 1, wrong = 0 where id;
    update public.site_lock set code_hash = public.site_code_hash(salt, c) where id;
  end if;
  if p_locked and exists (select 1 from public.site_lock where id and code_hash is null) then raise exception 'Choose a passcode first.'; end if;
  update public.site_lock set locked = p_locked where id;
  insert into public.audit (actor, actor_email, action, target, detail)
  values (auth.uid(), (select email from public.profiles where id = auth.uid()), 'website lock', case when p_locked then 'on' else 'off' end,
          case when c is not null then 'new passcode' else '' end);
  return public.site_lock_state();
end $$;
revoke all on function public.set_site_lock(boolean, text) from public, anon;
grant execute on function public.set_site_lock(boolean, text) to authenticated;
