-- Ballastline: database security self-check. READ-ONLY: it changes nothing, so it's safe to run any time.
-- Paste into Supabase -> SQL Editor -> Run. Every row in the result is something to look at; no rows = all clear.
-- (Supabase -> Advisors -> Security Advisor checks many of the same things; run both once a month.)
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
    and p.proname not in ('is_admin')),   -- is_admin only answers yes/no for the person asking: safe to share
staff as (             -- who has staff powers right now (check it's only people you expect)
  select 'STAFF ACCOUNT (check you expect it)' as problem, coalesce(email, id::text) || ' = ' || role as item, 'Remove in Admin -> Tools -> Team if not' as fix
  from public.profiles where role in ('admin', 'owner'))
select * from no_rls union all select * from anon_grants union all select * from open_policies
union all select * from definer_no_path union all select * from definer_exec union all select * from staff
order by 1, 2;
