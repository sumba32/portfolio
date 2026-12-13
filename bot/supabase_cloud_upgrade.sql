-- Portfolio Command: cloud bots + admin upgrade.
-- Paste ALL of this into Supabase -> SQL Editor -> New query -> Run. Safe to run again.

-- ---------------------------------------------------------------- the bots' saved files (only the bot's secret key can touch them)
create table if not exists public.bot_files (
  path text primary key,
  body text not null,
  updated_at timestamptz not null default now()
);
alter table public.bot_files enable row level security;
revoke all on public.bot_files from anon, authenticated;

-- ---------------------------------------------------------------- every bot run (Admin -> System)
create table if not exists public.bot_runs (
  id bigserial primary key,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  runner text not null default 'cloud',
  ok boolean,
  checks int not null default 0,
  trades int not null default 0,
  summary text,
  error text
);
create index if not exists bot_runs_started on public.bot_runs (started_at desc);
alter table public.bot_runs enable row level security;
drop policy if exists "admins read runs" on public.bot_runs;
create policy "admins read runs" on public.bot_runs for select to authenticated using (public.is_admin());

-- ---------------------------------------------------------------- alerts (admins see all; each client sees their own)
create table if not exists public.alerts (
  id bigserial primary key,
  created_at timestamptz not null default now(),
  portfolio_id text,
  client uuid references auth.users(id) on delete cascade,
  level text not null default 'info' check (level in ('info', 'good', 'warn', 'error')),
  title text not null,
  body text,
  seen boolean not null default false
);
create index if not exists alerts_created on public.alerts (created_at desc);
alter table public.alerts enable row level security;
drop policy if exists "read own alerts" on public.alerts;
create policy "read own alerts" on public.alerts for select to authenticated using (client = auth.uid() or public.is_admin());
drop policy if exists "mark own alerts seen" on public.alerts;
create policy "mark own alerts seen" on public.alerts for update to authenticated
  using (client = auth.uid() or public.is_admin()) with check (client = auth.uid() or public.is_admin());

-- ---------------------------------------------------------------- app-wide switches (admins change them in the app)
create table if not exists public.app_settings (
  key text primary key check (key in ('runner', 'trading_paused', 'announcement', 'signup_mode')),
  value jsonb not null,
  updated_at timestamptz not null default now(),
  updated_by text
);
insert into public.app_settings (key, value) values
  ('runner', '"pc"'), ('trading_paused', 'false'),
  ('announcement', '{"text": "", "active": false}'), ('signup_mode', '"open"')
on conflict (key) do nothing;
alter table public.app_settings enable row level security;
drop policy if exists "signed in read settings" on public.app_settings;
create policy "signed in read settings" on public.app_settings for select to authenticated using (true);
drop policy if exists "admins change settings" on public.app_settings;
create policy "admins change settings" on public.app_settings for update to authenticated using (public.is_admin()) with check (public.is_admin());

create or replace function public.settings_audit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is not null then
    new.updated_by := (select email from public.profiles where id = auth.uid());
    new.updated_at := now();
    insert into public.audit (actor, actor_email, action, target, detail)
    values (auth.uid(), new.updated_by, 'setting', new.key, left(new.value::text, 300));
  end if;
  return new;
end $$;
drop trigger if exists app_settings_audit on public.app_settings;
create trigger app_settings_audit before update on public.app_settings for each row execute function public.settings_audit();

-- ---------------------------------------------------------------- invite codes (Admin -> Sign-ups)
create table if not exists public.invites (
  code text primary key check (code ~ '^[A-Z0-9-]{6,32}$'),
  note text,
  uses_left int not null default 1 check (uses_left >= 0 and uses_left <= 1000),
  expires_at timestamptz,
  created_by text,
  created_at timestamptz not null default now()
);
alter table public.invites enable row level security;
drop policy if exists "admins manage invites" on public.invites;
create policy "admins manage invites" on public.invites for all to authenticated using (public.is_admin()) with check (public.is_admin());

create or replace function public.invite_audit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then return coalesce(new, old); end if;
  if tg_op = 'INSERT' then new.created_by := (select email from public.profiles where id = auth.uid()); end if;
  insert into public.audit (actor, actor_email, action, target, detail)
  values (auth.uid(), (select email from public.profiles where id = auth.uid()), 'invite ' || lower(tg_op),
          coalesce(new.code, old.code), coalesce(new.note, old.note, ''));
  return coalesce(new, old);
end $$;
drop trigger if exists invites_audit on public.invites;
create trigger invites_audit before insert or update or delete on public.invites for each row execute function public.invite_audit();

-- new accounts: open, invite-only, or closed (the owner can always sign up)
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
declare m text; c text; n int;
begin
  m := coalesce((select value #>> '{}' from public.app_settings where key = 'signup_mode'), 'open');
  if lower(new.email) <> lower(public.owner_email()) then
    if m = 'closed' then
      raise exception 'SIGNUPS_CLOSED: new accounts are paused right now';
    elsif m = 'invite' then
      c := upper(trim(coalesce(new.raw_user_meta_data->>'invite', '')));
      update public.invites set uses_left = uses_left - 1
       where code = c and uses_left > 0 and (expires_at is null or expires_at > now());
      get diagnostics n = row_count;
      if n = 0 then raise exception 'INVITE_REQUIRED: a valid invite code is needed to sign up'; end if;
      insert into public.audit (actor, actor_email, action, target, detail) values (new.id, new.email, 'invite used', c, '');
    end if;
  end if;
  insert into public.profiles (id, email, full_name, role)
  values (new.id, new.email, coalesce(new.raw_user_meta_data->>'full_name', ''),
          case when lower(new.email) = lower(public.owner_email()) then 'owner' else 'client' end)
  on conflict (id) do nothing;
  return new;
end $$;

-- ---------------------------------------------------------------- commands: admins can also add or take out practice money
alter table public.commands drop constraint if exists commands_action_check;
alter table public.commands add constraint commands_action_check
  check (action in ('pause', 'resume', 'mode', 'approve', 'reject', 'stop', 'unstop', 'add_cash'));

-- clients approve or reject only their own trades (repeated here in case the earlier update wasn't run)
drop policy if exists "clients approve own trades" on public.commands;
create policy "clients approve own trades" on public.commands for insert to authenticated
  with check (requested_by = auth.uid() and status = 'pending' and action in ('approve', 'reject')
              and exists (select 1 from public.portfolios p where p.id = portfolio_id and p.client = auth.uid()));
drop policy if exists "clients see own commands" on public.commands;
create policy "clients see own commands" on public.commands for select to authenticated using (requested_by = auth.uid());

-- a client's saved answers can't be used to fill the database
alter table public.client_data drop constraint if exists client_data_size;
alter table public.client_data add constraint client_data_size check (octet_length(data::text) < 200000) not valid;

-- ---------------------------------------------------------------- permissions
revoke all on public.bot_runs, public.alerts, public.app_settings, public.invites from anon;
grant select on public.bot_runs to authenticated;
grant select on public.alerts to authenticated;
grant update (seen) on public.alerts to authenticated;
grant select on public.app_settings to authenticated;
grant update (value) on public.app_settings to authenticated;
grant select, insert, update, delete on public.invites to authenticated;
grant all on public.bot_files, public.bot_runs, public.alerts, public.app_settings, public.invites to service_role;
grant usage on all sequences in schema public to service_role;

select 'Cloud upgrade complete' as result;
