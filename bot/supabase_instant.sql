-- Portfolio Command: instant wake-up. When a client approves trades, an admin sends a command, or a new client
-- funds their account, the database asks GitHub to start a bot run right away (usually done in about a minute)
-- instead of waiting for the next 15-minute run. The 15-minute schedule stays on as the backup.
--
-- BEFORE RUNNING: replace PASTE_YOUR_TOKEN_HERE below with your GitHub token (fine-grained, only the
-- sumba32/portfolio repository, permission "Actions: Read and write"). It's stored encrypted in Supabase Vault.
-- Then paste ALL of this into Supabase -> SQL Editor -> New query -> Run. Safe to run again.

create extension if not exists pg_net;

-- the token (encrypted). Running this file again with a new token replaces the old one.
do $$
declare t text := 'PASTE_YOUR_TOKEN_HERE';
begin
  if t like 'github_pat_%' then
    if exists (select 1 from vault.secrets where name = 'github_wake_token') then
      perform vault.update_secret((select id from vault.secrets where name = 'github_wake_token'), t);
    else
      perform vault.create_secret(t, 'github_wake_token', 'Starts the portfolio bot run on GitHub');
    end if;
  end if;
end $$;

-- when the last wake-up was sent (so a burst of clicks starts only one run)
create table if not exists public.bot_wake (id int primary key default 1 check (id = 1), last_at timestamptz);
insert into public.bot_wake (id, last_at) values (1, null) on conflict (id) do nothing;
alter table public.bot_wake enable row level security;
revoke all on public.bot_wake from anon, authenticated;

create or replace function public.wake_bots() returns void
language plpgsql security definer set search_path = '' as $$
declare tok text; last timestamptz;
begin
  select last_at into last from public.bot_wake where id = 1 for update;
  if last is not null and last > now() - interval '45 seconds' then return; end if;   -- one run is already on its way
  select decrypted_secret into tok from vault.decrypted_secrets where name = 'github_wake_token' limit 1;
  if tok is null or tok not like 'github_pat_%' then return; end if;                    -- not set up: the schedule still runs
  update public.bot_wake set last_at = now() where id = 1;
  perform net.http_post(
    url := 'https://api.github.com/repos/sumba32/portfolio/actions/workflows/bots.yml/dispatches',
    body := '{"ref": "main"}'::jsonb,
    headers := jsonb_build_object('Authorization', 'Bearer ' || tok, 'Accept', 'application/vnd.github+json',
                                  'X-GitHub-Api-Version', '2022-11-28', 'User-Agent', 'portfolio-command',
                                  'Content-Type', 'application/json'),
    timeout_milliseconds := 5000);
exception when others then
  null;                                                    -- never let a wake-up problem block a client's click
end $$;
revoke execute on function public.wake_bots() from public, anon, authenticated;

create or replace function public.wake_on_command() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.status = 'pending' then perform public.wake_bots(); end if;
  return new;
end $$;
drop trigger if exists commands_wake on public.commands;
create trigger commands_wake after insert on public.commands for each row execute function public.wake_on_command();

create or replace function public.wake_on_funding() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if (new.data ? 'funded') and (tg_op = 'INSERT' or not (old.data ? 'funded')) then perform public.wake_bots(); end if;
  return new;
end $$;
drop trigger if exists client_data_wake on public.client_data;
create trigger client_data_wake after insert or update on public.client_data for each row execute function public.wake_on_funding();

-- tell the app that changes now happen within a minute or two
alter table public.app_settings drop constraint if exists app_settings_key_check;
alter table public.app_settings add constraint app_settings_key_check
  check (key in ('runner', 'trading_paused', 'announcement', 'signup_mode', 'wake'));
insert into public.app_settings (key, value)
values ('wake', to_jsonb(exists (select 1 from vault.decrypted_secrets where name = 'github_wake_token' and decrypted_secret like 'github_pat_%')))
on conflict (key) do update set value = excluded.value;

select case when exists (select 1 from vault.decrypted_secrets where name = 'github_wake_token' and decrypted_secret like 'github_pat_%')
            then 'Instant wake-up is ON' else 'Installed, but no token yet: replace PASTE_YOUR_TOKEN_HERE and run again' end as result;
