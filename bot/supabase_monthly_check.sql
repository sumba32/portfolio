-- Ballastline: the monthly security self-check, run automatically by the bot (#139).
-- Paste into Supabase -> SQL Editor -> Run once. Safe to run again.
--  1. Signed-out visitors could ask the database for the owner's email (owner_email()). This stops that; new sign-ups
--     still work because the sign-up step runs with the database's own powers.
--  2. security_self_check(): the same read-only check as bot/security_check.sql, plus "an update wasn't run yet".
--     Only the bot's secret key can call it. On the first run of each month the bot runs it and pings the owners' phones.

revoke execute on function public.owner_email() from public, anon;

create or replace function public.security_self_check() returns table (problem text, item text, fix text)
language sql stable security definer set search_path = public, pg_catalog as $$
with
no_rls as (            -- a table anyone with the public key could read or change if it has grants
  select 'TABLE WITHOUT ROW-LEVEL SECURITY' as problem, n.nspname || '.' || c.relname as item,
         'Turn on row-level security: alter table ' || n.nspname || '.' || c.relname || ' enable row level security;' as fix
  from pg_class c join pg_namespace n on n.oid = c.relnamespace
  where c.relkind in ('r', 'p') and n.nspname = 'public' and not c.relrowsecurity),
anon_grants as (       -- signed-out visitors should only ever insert into the waitlist
  select distinct 'SIGNED-OUT VISITORS HAVE ACCESS' as problem, table_schema || '.' || table_name || ' (' || privilege_type || ')' as item,
         'Check this is meant to be public; otherwise: revoke all on ' || table_schema || '.' || table_name || ' from anon;' as fix
  from information_schema.role_table_grants
  where grantee = 'anon' and table_schema = 'public' and not (table_name = 'waitlist' and privilege_type = 'INSERT')),
open_policies as (     -- a rule that lets everyone through
  select 'RULE THAT ALLOWS EVERYONE' as problem, schemaname || '.' || tablename || ': "' || policyname || '"' as item,
         'Make sure this table is meant to be readable by everyone' as fix
  from pg_policies
  where schemaname = 'public' and (qual = 'true' or with_check = 'true') and ('public' = any(roles) or 'anon' = any(roles))
    and not (tablename = 'waitlist' and cmd = 'INSERT')),  -- joining the waitlist is meant to be open to everyone
definer_no_path as (   -- a powerful function that could be tricked into running someone else's code
  select 'POWERFUL FUNCTION WITHOUT A FIXED SEARCH PATH' as problem, n.nspname || '.' || p.proname as item,
         'Add: set search_path = public  (to the function definition)' as fix
  from pg_proc p join pg_namespace n on n.oid = p.pronamespace
  where n.nspname = 'public' and p.prosecdef
    and not exists (select 1 from unnest(coalesce(p.proconfig, '{}')) cfg where cfg like 'search_path=%')),
definer_exec as (      -- powerful functions anyone signed out can call
  select 'SIGNED-OUT VISITORS CAN RUN A POWERFUL FUNCTION' as problem, n.nspname || '.' || p.proname as item,
         'Unless it is meant for the public: revoke all on function ' || n.nspname || '.' || p.proname || ' from public, anon;' as fix
  from pg_proc p join pg_namespace n on n.oid = p.pronamespace
  where n.nspname = 'public' and p.prosecdef and has_function_privilege('anon', p.oid, 'execute')
    and p.prorettype <> 'trigger'::regtype
    and p.proname not in ('is_admin', 'site_lock_state', 'open_site', 'report_app_error')),   -- is_admin only answers yes/no for the person asking; the passcode screen; error reports (write-only)
staff as (             -- who has staff powers right now (check it's only people you expect)
  select 'STAFF ACCOUNT (check you expect it)' as problem, coalesce(email, id::text) || ' = ' || role as item, 'Remove in Admin -> Tools -> Team if not' as fix
  from public.profiles where role in ('admin', 'owner')),
missing as (           -- a database update that hasn't been run yet (paste the named file into the SQL Editor)
  select 'DATABASE UPDATE NOT RUN YET' as problem, x.item, 'Paste bot/' || x.file || ' into Supabase -> SQL Editor -> Run (safe to run again)' as fix
  from (values ('client_notes', 'supabase_records.sql'), ('signatures', 'supabase_records.sql'), ('legal_holds', 'supabase_records.sql'),
               ('waitlist', 'supabase_waitlist.sql'), ('complaints', 'supabase_oversight.sql')) as x(item, file)
  where to_regclass('public.' || x.item) is null
  union all
  select 'DATABASE UPDATE NOT RUN YET', x.item || '()', 'Paste bot/' || x.file || ' into Supabase -> SQL Editor -> Run (safe to run again)'
  from (values ('staff_may_touch', 'supabase_records.sql'), ('admin_account_info', 'supabase_records.sql'),
               ('admin_account_action', 'supabase_records.sql'), ('log_view_as', 'supabase_records.sql')) as x(item, file)
  where not exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = x.item)),
anon_fns as (          -- any function signed-out visitors can call that could reveal something
  select 'SIGNED-OUT VISITORS CAN RUN A FUNCTION' as problem, n.nspname || '.' || p.proname as item,
         'Unless it is meant for the public: revoke execute on function ' || n.nspname || '.' || p.proname || ' from public, anon;' as fix
  from pg_proc p join pg_namespace n on n.oid = p.pronamespace
  where n.nspname = 'public' and not p.prosecdef and p.prokind = 'f' and has_function_privilege('anon', p.oid, 'execute')
    and p.prorettype <> 'trigger'::regtype and p.proname in ('owner_email'))
select * from no_rls union all select * from anon_grants union all select * from open_policies
union all select * from definer_no_path union all select * from definer_exec union all select * from staff
union all select * from missing union all select * from anon_fns
order by 1, 2
$$;
revoke all on function public.security_self_check() from public, anon, authenticated;
grant execute on function public.security_self_check() to service_role;
