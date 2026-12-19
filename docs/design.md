# Design notes

## The problem

A cron job that breaks doesn't tell anyone. The script stops, the log file stops growing, and you
find out weeks later when you need the backup. Uptime tools don't catch this, because there is no web
page to visit.

JobPulse flips it around. The job reports in when it finishes, and silence is the alarm. Websites are
checked the usual way, since one dashboard is nicer than two.

[Healthchecks.io](https://healthchecks.io), Cronitor and UptimeRobot already do this well. This project
isn't trying to replace them. The goal is a version small enough to read in an evening that still
handles the hard parts properly.

## What it does, and what it doesn't

It has accounts, website checks, job pings, incidents, webhook alerts, live updates and a public
status page.

It doesn't have teams, billing, email alerts, checks from several regions or cron expression parsing.
Each is useful, but none of them teaches anything the current pieces don't.

## Choices worth explaining

**Why is there a queue?** A slow website can take 10 seconds to answer. If the scheduler made the
request itself, every other check would wait. So it only decides *what* is due, and workers do the
waiting. Need more capacity? Start more workers.

**Why not Celery?** The queue needs two Redis commands, `LPUSH` and `BRPOP`. You can read all of it
in `jobs.py`. The cost is that a job is lost if a worker dies while holding it. For checks that's fine,
because the next one is a minute away. A lost alert is worse. With more time I'd move alerts to a
database table and delete each one only after it's delivered.

**Why are jobs and websites treated differently when they fail?** A website has to fail twice in a row
before we call it down, because single blips are common. A job gets one chance, because it already has a
grace period.

**Why does a new job start as "waiting"?** The clock starts at the first ping. Otherwise you'd get an
alert while you were still editing your crontab.

**What if two processes update the same monitor?** Each one locks the monitor's row first
(`SELECT … FOR UPDATE`). Without that, a ping and a missed deadline landing together could open two
incidents. The scheduler adds `SKIP LOCKED`, so a second scheduler would skip rows instead of waiting.

**What happens when you pause something that's down?** Its incident closes, but no "back up" message goes
out, because it isn't back up. You just stopped watching.

**Why server-sent events and not WebSockets?** Updates only go one way. SSE is plain HTTP and the
browser reconnects by itself.

**Why a cookie and not a token in local storage?** JavaScript can't read an `HttpOnly` cookie, so a
script injection bug can't steal the session.

## The risky part: visiting URLs that strangers type in

Someone could add `http://169.254.169.254/`, which on many clouds returns server credentials, or point
a domain at `127.0.0.1`. `outbound.py` handles this by:

1. looking up the hostname and refusing it if any address is private
2. connecting to that exact address, so the DNS answer can't change in between
3. not following redirects
4. never downloading the response body

Alert webhooks go through the same code.
