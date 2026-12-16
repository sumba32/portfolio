-- Ballastline: clients can ask the bot for a real test notification (Settings -> Notifications -> Send a test).
-- Paste into Supabase -> SQL Editor -> Run. Safe to run again.
-- Only that one exact request, only for yourself, and at most 3 in any 10 minutes (each one wakes the bot).

drop policy if exists "clients ask for a test notification" on public.commands;
create policy "clients ask for a test notification" on public.commands for insert to authenticated
  with check (requested_by = auth.uid() and status = 'pending' and portfolio_id = '_push_test'
              and action = 'mode' and value = 'push:test');

create or replace function public.push_test_limit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.portfolio_id = '_push_test' and not public.is_admin() and
     (select count(*) from public.commands c where c.portfolio_id = '_push_test' and c.requested_by = new.requested_by
        and c.requested_at > now() - interval '10 minutes') >= 3 then
    raise exception 'Too many test notifications. Wait a few minutes and try again.';
  end if;
  return new;
end $$;
drop trigger if exists push_test_limit on public.commands;
create trigger push_test_limit before insert on public.commands for each row execute function public.push_test_limit();
revoke all on function public.push_test_limit() from public, anon, authenticated;
