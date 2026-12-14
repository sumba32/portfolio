-- Ballastline: the database's own alarm clock for the bots.
-- GitHub's built-in timer ("schedule" in bots.yml) is unreliable on new repositories: it never fired here.
-- This makes Supabase start the bot run on the same times instead, using the instant wake-up that's already set up
-- (supabase_instant.sql: wake_bots() and the github_wake_token in the Vault). Safe to run more than once.
-- Times are UTC, like GitHub's: 13:00-22:59 UTC = 5 AM-2:59 PM Pacific in winter (6 AM-3:59 PM in summer).
-- If GitHub's timer also starts working, runs just line up behind each other; the bot never checks twice a day.

create extension if not exists pg_cron;

-- remove older copies of these jobs, then add them fresh
select cron.unschedule(jobname) from cron.job where jobname like 'ballastline_%';

select cron.schedule('ballastline_weekdays', '7,22,37,52 13-22 * * 1-5', 'select public.wake_bots()');  -- every 15 min, weekday mornings to market close
select cron.schedule('ballastline_nights',   '41 0-12/3,23 * * *',        'select public.wake_bots()');  -- every ~3 hours the rest of the time
select cron.schedule('ballastline_weekends', '41 13-22/3 * * 0,6',        'select public.wake_bots()');  -- weekend daytime

-- shows the three jobs (and, after a while, whether they ran) at the bottom of the SQL Editor
select jobname, schedule, active from cron.job where jobname like 'ballastline_%' order by jobname;
