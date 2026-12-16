-- Ballastline: "a retirement plan for your crew" interest list (#191). Adds a few columns to the waitlist so
-- California shop owners can say they're interested. Nothing is offered yet; this only measures demand.
-- Paste into Supabase -> SQL Editor -> Run. Safe to run again. Run AFTER supabase_waitlist.sql.
alter table public.waitlist add column if not exists kind text not null default 'person';
alter table public.waitlist add column if not exists business text;
alter table public.waitlist add column if not exists crew_size int;
alter table public.waitlist add column if not exists has_plan text;
alter table public.waitlist drop constraint if exists waitlist_crew_fields;
alter table public.waitlist add constraint waitlist_crew_fields check (
  kind in ('person', 'crew')
  and (business is null or char_length(business) <= 120)
  and (crew_size is null or crew_size between 1 and 500)
  and (has_plan is null or has_plan in ('none', 'calsavers', 'plan', 'unsure')));
-- the same email can be on the personal list and the crew list once each
drop index if exists public.waitlist_email_once;
create unique index if not exists waitlist_email_kind_once on public.waitlist (lower(email), kind);
