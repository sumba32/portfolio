-- Ballastline: every payment, approval and request gets its own ID number, and each ID is kept only once (#245).
-- So a double tap, or trying again after the connection dropped, can't save a payment twice or send two withdrawals.
-- Paste into Supabase -> SQL Editor -> Run. Safe to run again. It changes no existing rows: older ones have no ID.

alter table public.commands add column if not exists request_id uuid;
alter table public.requests add column if not exists request_id uuid;
create unique index if not exists commands_request_id_once on public.commands (request_id);
create unique index if not exists requests_request_id_once on public.requests (request_id);

-- the app sends the ID along; who may add a row is still decided by the same row-level security rules as before
grant insert (request_id) on public.commands, public.requests to authenticated;

notify pgrst, 'reload schema';                             -- tell Supabase's API about the new column right away

select 'Request IDs are on' as result;
