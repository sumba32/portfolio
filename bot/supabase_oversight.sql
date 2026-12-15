-- Ballastline: oversight records for Admin (trade reviews, complaints, email log, access review).
-- Paste ALL of this into Supabase -> SQL Editor -> New query -> Run. Safe to run again.
-- Run AFTER supabase_cloud_upgrade.sql (it uses public.is_admin() and public.audit from there).

-- ---------------------------------------------------------------- daily trade review sign-offs (Admin -> Trade review)
create table if not exists public.reviews (
  id bigserial primary key,
  kind text not null default 'trades' check (kind in ('trades', 'exceptions', 'suitability')),
  day date not null,
  note text,
  reviewed_by uuid default auth.uid(),
  reviewer_email text,
  reviewed_at timestamptz not null default now(),
  unique (kind, day)
);
alter table public.reviews enable row level security;
drop policy if exists "admins read reviews" on public.reviews;
create policy "admins read reviews" on public.reviews for select to authenticated using (public.is_admin());
drop policy if exists "admins add reviews" on public.reviews;
create policy "admins add reviews" on public.reviews for insert to authenticated with check (public.is_admin());
-- no update or delete policy: a sign-off can't be changed or removed afterwards

-- ---------------------------------------------------------------- complaints log (kept, never deleted)
create table if not exists public.complaints (
  id bigserial primary key,
  received_on date not null default current_date,
  client uuid,
  from_text text,
  summary text not null check (length(summary) between 1 and 2000),
  action text check (action is null or length(action) <= 2000),
  status text not null default 'open' check (status in ('open', 'closed')),
  closed_on date,
  created_by uuid default auth.uid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.complaints enable row level security;
drop policy if exists "admins read complaints" on public.complaints;
create policy "admins read complaints" on public.complaints for select to authenticated using (public.is_admin());
drop policy if exists "admins add complaints" on public.complaints;
create policy "admins add complaints" on public.complaints for insert to authenticated with check (public.is_admin());
drop policy if exists "admins update complaints" on public.complaints;
create policy "admins update complaints" on public.complaints for update to authenticated using (public.is_admin()) with check (public.is_admin());
-- no delete policy: complaint records are kept

-- ---------------------------------------------------------------- every client email the bot tried to send (Admin -> Emails)
-- written only by the bot's secret key; admins read all, each client could read their own
create table if not exists public.email_log (
  id bigserial primary key,
  sent_at timestamptz not null default now(),
  client uuid,
  to_email text,
  kind text,
  subject text,
  ok boolean,
  error text
);
create index if not exists email_log_sent on public.email_log (sent_at desc);
alter table public.email_log enable row level security;
drop policy if exists "read email log" on public.email_log;
create policy "read email log" on public.email_log for select to authenticated using (public.is_admin() or client = auth.uid());
revoke insert, update, delete on public.email_log from anon, authenticated;

-- ---------------------------------------------------------------- write reviews and complaints to the audit log
create or replace function public.oversight_audit() returns trigger
language plpgsql security definer set search_path = public as $$
declare who text := (select email from public.profiles where id = auth.uid());
begin
  if tg_table_name = 'reviews' then
    new.reviewer_email := who;
    insert into public.audit (actor, actor_email, action, target, detail) values (auth.uid(), who, 'review', new.kind, new.day::text);
  else
    new.updated_at := now();
    if new.status = 'closed' and new.closed_on is null then new.closed_on := current_date; end if;
    insert into public.audit (actor, actor_email, action, target, detail)
    values (auth.uid(), who, case when tg_op = 'INSERT' then 'complaint added' else 'complaint updated' end, 'complaint', left(new.summary, 200));
  end if;
  return new;
end $$;
drop trigger if exists reviews_audit on public.reviews;
create trigger reviews_audit before insert on public.reviews for each row execute function public.oversight_audit();
drop trigger if exists complaints_audit on public.complaints;
create trigger complaints_audit before insert or update on public.complaints for each row execute function public.oversight_audit();

-- ---------------------------------------------------------------- access review: staff, their two-step status and last sign-in
create or replace function public.access_review()
returns table (email text, role text, two_step boolean, last_sign_in timestamptz, joined timestamptz)
language sql stable security definer set search_path = public, auth as $$
  select p.email, p.role,
         exists (select 1 from auth.mfa_factors f where f.user_id = p.id and f.status = 'verified'),
         u.last_sign_in_at, u.created_at
  from public.profiles p join auth.users u on u.id = p.id
  where public.is_admin() and p.role in ('admin', 'owner')
  order by p.role desc, p.email;
$$;
revoke all on function public.access_review() from public, anon;
grant execute on function public.access_review() to authenticated;

-- ---------------------------------------------------------------- permissions (this project doesn't give new tables to signed-in users automatically)
-- Row-level security above still decides WHICH rows; these grants only allow the kind of access.
grant select, insert on public.reviews to authenticated;
grant select, insert, update on public.complaints to authenticated;
grant select on public.email_log to authenticated;
grant usage, select on sequence public.reviews_id_seq, public.complaints_id_seq to authenticated;
-- the bot (secret key) writes the email log
grant all on public.reviews, public.complaints, public.email_log to service_role;
grant usage, select on sequence public.reviews_id_seq, public.complaints_id_seq, public.email_log_id_seq to service_role;
-- nobody signed out can touch any of it
revoke all on public.reviews, public.complaints, public.email_log from anon;
