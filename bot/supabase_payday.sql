-- Ballastline: Payday Split (#187). Clients can add PRACTICE money to their own account ("add the investing part").
-- Paste into Supabase -> SQL Editor -> Run. Safe to run again.
-- Only: their own portfolio, a whole-cents amount from $1 to $100,000, at most 10 a day (each one wakes the bot).
-- The bot itself refuses money for any account that isn't a practice account (cloud_sync.apply_command), so this
-- can never move real money. Withdrawals still go through Requests, as before.

drop policy if exists "clients add own practice money" on public.commands;
create policy "clients add own practice money" on public.commands for insert to authenticated
  with check (requested_by = auth.uid() and status = 'pending' and action = 'add_cash'
              and case when value ~ '^[0-9]{1,6}(\.[0-9]{1,2})?$' then value::numeric between 1 and 100000 else false end
              and exists (select 1 from public.portfolios p where p.id = portfolio_id and p.client = auth.uid()));

create or replace function public.payday_cash_limit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.action = 'add_cash' and not public.is_admin() and
     (select count(*) from public.commands c where c.action = 'add_cash' and c.requested_by = new.requested_by
        and c.requested_at > now() - interval '1 day') >= 10 then
    raise exception 'Too many practice deposits today. Try again tomorrow.';
  end if;
  return new;
end $$;
drop trigger if exists payday_cash_limit on public.commands;
create trigger payday_cash_limit before insert on public.commands for each row execute function public.payday_cash_limit();
revoke all on function public.payday_cash_limit() from public, anon, authenticated;
