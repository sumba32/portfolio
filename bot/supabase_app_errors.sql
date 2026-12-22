-- Ellesmont: a short, anonymous note about each kind of error the app hits on someone's phone (#435).
-- Runs by itself once its pull request is approved and merged. Safe to run again. Needs supabase_cloud_upgrade.sql.
--
-- What is kept: the error's text (emails, numbers and quoted text removed), the page's name, the kind of device, how many
-- times it happened. Never who it happened to. At most 200 kinds, and at most 300 reports an hour from everyone together.

create table if not exists public.app_errors (
  id bigint generated always as identity primary key,
  mark text not null unique,                -- the same error on the same page is one row
  message text not null,
  page text not null default '',
  place text not null default '',           -- file and line in our own code
  device text not null default '',          -- of the latest report
  times int not null default 1,
  first_at timestamptz not null default now(),
  last_at timestamptz not null default now(),
  fixed boolean not null default false,
  told boolean not null default false       -- the owners were pinged about it
);
create index if not exists app_errors_last on public.app_errors (last_at desc);
alter table public.app_errors enable row level security;
revoke all on public.app_errors from public, anon, authenticated;
grant select on public.app_errors to authenticated;
grant select, update, delete on public.app_errors to service_role;
drop policy if exists "staff read app errors" on public.app_errors;
create policy "staff read app errors" on public.app_errors for select to authenticated using (public.is_admin());

create table if not exists public.app_error_hour (id boolean primary key default true check (id), hour timestamptz not null default date_trunc('hour', now()), n int not null default 0);
insert into public.app_error_hour (id) values (true) on conflict (id) do nothing;
alter table public.app_error_hour enable row level security;      -- no policies on purpose: only the function below
revoke all on public.app_error_hour from public, anon, authenticated;

create or replace function public.clean_error(p text, p_max int) returns text
language sql immutable set search_path = '' as $$
  select left(btrim(regexp_replace(regexp_replace(regexp_replace(regexp_replace(coalesce(p, ''),
    '[^[:space:]]+@[^[:space:]]+', '[email]', 'g'), '"[^"]*"', '"..."', 'g'), '[0-9][0-9,.]{2,}', '#', 'g'), '[[:cntrl:]]+', ' ', 'g')), p_max) $$;
revoke all on function public.clean_error(text, int) from public, anon, authenticated;

create or replace function public.report_app_error(p_message text, p_page text, p_place text, p_device text) returns void
language plpgsql security definer set search_path = '' as $$
declare m text := public.clean_error(p_message, 240); pg text := left(regexp_replace(coalesce(p_page, ''), '[^a-z-]', '', 'g'), 30);
        pl text := left(regexp_replace(coalesce(p_place, ''), '[^A-Za-z0-9_.:/-]', '', 'g'), 80); dv text := public.clean_error(p_device, 40); k text; c int;
begin
  if m = '' then return; end if;
  update public.app_error_hour set n = case when hour < date_trunc('hour', now()) then 1 else n + 1 end, hour = date_trunc('hour', now()) where id returning n into c;
  if c is null or c > 300 then return; end if;
  k := encode(sha256(convert_to(m || '|' || pg, 'UTF8')), 'hex');
  -- seen before: count it. If it was marked fixed and came back, it's open again and the owners hear about it
  update public.app_errors set times = times + 1, last_at = now(), device = dv, place = pl, told = told and not fixed, fixed = false where mark = k;
  if found then return; end if;
  if (select count(*) from public.app_errors) >= 200 then
    delete from public.app_errors where id = (select id from public.app_errors where fixed or last_at < now() - interval '60 days' order by last_at limit 1);
    if not found then return; end if;
  end if;
  insert into public.app_errors (mark, message, page, place, device) values (k, m, pg, pl, dv) on conflict (mark) do nothing;
end $$;
revoke all on function public.report_app_error(text, text, text, text) from public;
grant execute on function public.report_app_error(text, text, text, text) to anon, authenticated;

create or replace function public.fix_app_error(p_id bigint) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if public.is_admin() is not true then raise exception 'Only staff with their two-step code can do this.'; end if;
  update public.app_errors set fixed = true where id = p_id;
end $$;
revoke all on function public.fix_app_error(bigint) from public, anon;
grant execute on function public.fix_app_error(bigint) to authenticated;
