-- Ballastline: rewards (#145). Invite-a-friend links and fee-free months for finishing the lessons.
-- Paste into Supabase -> SQL Editor -> Run. Safe to run again.
--
-- The rewards (keep these numbers in step with REWARDS in index.html and legal/rewards.html):
--   - A friend signs up with your link and finishes setting up (agreements signed, practice account funded):
--     you BOTH get 1 fee-free month. You can earn up to 6 fee-free months a calendar year from invites.
--   - Finishing all the Learn lessons with every quick check right: 1 fee-free month.
--   Smaller from 2027-01-15 (owners' decision, Dec 15, 2026, with the 30 days' notice the rules page promises).
--   Anything finished before that keeps the old amounts: 6 each per invite (up to 12 a year), 3 for the lessons.
-- Fees aren't charged in the test version; earned months are kept and used once real accounts open.
-- Who referred whom can only be written by these functions (never directly by the app), so it can't be faked
-- by editing your own data, and every client sees only their own invites.

create table if not exists public.referral_codes (
  user_id uuid primary key references auth.users(id) on delete cascade,
  code text not null unique check (code ~ '^[A-F0-9]{8}$'),
  created_at timestamptz not null default now());

create table if not exists public.referrals (
  friend uuid primary key references auth.users(id) on delete cascade,   -- one referrer per person, ever
  referrer uuid not null references auth.users(id) on delete cascade,
  code text not null,
  joined_at timestamptz not null default now(),
  finished_at timestamptz,                                               -- set when the friend finishes setting up
  check (friend <> referrer));
create index if not exists referrals_referrer on public.referrals (referrer);

alter table public.referral_codes enable row level security;
alter table public.referrals enable row level security;
drop policy if exists "own code" on public.referral_codes;
create policy "own code" on public.referral_codes for select to authenticated using (user_id = auth.uid() or public.is_admin());
drop policy if exists "own invites" on public.referrals;
create policy "own invites" on public.referrals for select to authenticated
  using (referrer = auth.uid() or friend = auth.uid() or public.is_admin());
revoke all on public.referral_codes, public.referrals from anon;
revoke insert, update, delete on public.referral_codes, public.referrals from authenticated;
grant select on public.referral_codes, public.referrals to authenticated;
grant all on public.referral_codes, public.referrals to service_role;

-- your invite code (made the first time you ask for it)
create or replace function public.my_referral_code() returns text
language plpgsql security definer set search_path = public as $$
declare c text; tries int := 0;
begin
  if auth.uid() is null then return null; end if;
  select code into c from public.referral_codes where user_id = auth.uid();
  while c is null and tries < 5 loop
    tries := tries + 1;
    begin
      c := upper(substr(md5(gen_random_uuid()::text), 1, 8));
      insert into public.referral_codes (user_id, code) values (auth.uid(), c);
    exception when unique_violation then
      c := null;
      select code into c from public.referral_codes where user_id = auth.uid();
    end;
  end loop;
  return c;
end $$;

-- a friend's account records who invited them (once, within 30 days of signing up, never your own code)
create or replace function public.claim_referral(ref_code text) returns text
language plpgsql security definer set search_path = public as $$
declare me uuid := auth.uid(); who uuid; made timestamptz;
begin
  if me is null then return 'sign in first'; end if;
  if exists (select 1 from public.referrals where friend = me) then return 'already'; end if;
  select user_id into who from public.referral_codes where code = upper(trim(coalesce(ref_code, '')));
  if who is null then return 'unknown code'; end if;
  if who = me then return 'own code'; end if;
  select created_at into made from auth.users where id = me;
  if made is null or made < now() - interval '30 days' then return 'too late'; end if;
  insert into public.referrals (friend, referrer, code) values (me, who, upper(trim(ref_code))) on conflict (friend) do nothing;
  perform public.referral_check(me);
  insert into public.audit (actor, actor_email, action, target, detail)
  values (me, (select email from public.profiles where id = me), 'joined with invite', who::text, upper(trim(ref_code)));
  return 'ok';
end $$;

-- marks the invite finished once the friend has signed the agreements and funded their practice account
create or replace function public.referral_check(uid uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  update public.referrals r set finished_at = now()
   where r.friend = uid and r.finished_at is null
     and exists (select 1 from public.client_data d where d.user_id = uid
                  and d.data ? 'agreed' and d.data ? 'funded');
end $$;

create or replace function public.referral_on_save() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  perform public.referral_check(new.user_id);
  return new;
end $$;
drop trigger if exists referral_on_save on public.client_data;
create trigger referral_on_save after insert or update on public.client_data for each row execute function public.referral_on_save();

-- what someone has earned (their own, or anyone's for staff)
create or replace function public.rewards_for(uid uuid) returns json
language plpgsql stable security definer set search_path = public as $$
declare joined int; finished int; from_invites int; invited_bonus int; lessons int; by_name text;
begin
  if uid is null or not (uid = auth.uid() or public.is_admin()) then raise exception 'Only your own rewards'; end if;
  select count(*), count(finished_at) into joined, finished from public.referrals where referrer = uid;
  select coalesce(sum(least(6 * old_n, 12) + least(new_n, 6)), 0) into from_invites
    from (select count(*) filter (where finished_at < date '2027-01-15') old_n,
                 count(*) filter (where finished_at >= date '2027-01-15') new_n
            from public.referrals where referrer = uid and finished_at is not null
           group by extract(year from finished_at)) y;
  select case when finished_at is null then 0 when finished_at < date '2027-01-15' then 6 else 1 end,
         coalesce(nullif(split_part(p.full_name, ' ', 1), ''), 'a friend')
    into invited_bonus, by_name
    from public.referrals r left join public.profiles p on p.id = r.referrer where r.friend = uid;
  select case when (d.data #>> '{learn,course}') is null then 0
              when (d.data #>> '{learn,course}') < '2027-01-15' then 3 else 1 end into lessons
    from public.client_data d where d.user_id = uid;
  return json_build_object('joined', joined, 'finished', finished, 'from_invites', from_invites,
    'invited_by', by_name, 'invited_bonus', coalesce(invited_bonus, 0), 'lessons', coalesce(lessons, 0),
    'months', from_invites + coalesce(invited_bonus, 0) + coalesce(lessons, 0));
end $$;

create or replace function public.my_rewards() returns json
language sql stable security definer set search_path = public as $$ select public.rewards_for(auth.uid()) $$;

revoke all on function public.my_referral_code(), public.claim_referral(text), public.my_rewards(), public.rewards_for(uuid)
  from public, anon;
grant execute on function public.my_referral_code(), public.claim_referral(text), public.my_rewards(), public.rewards_for(uuid)
  to authenticated;
revoke all on function public.referral_check(uuid), public.referral_on_save() from public, anon, authenticated;
