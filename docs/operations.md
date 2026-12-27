# Operating LinkIQ

## Data and deployment

Copy .env.example to .env for overrides. Use a dedicated database, a private Redis instance, a unique database password and an HTTPS reverse proxy for any network deployment. The Compose database password is a development default. Set POSTGRES_PASSWORD before first initialization. Use URL-safe characters in the Compose password. Keep the database and cache off public interfaces. Restrict access to API documentation and logs at the proxy as appropriate.

Set BASE_URL to the exact public HTTPS origin. Forward the canonical Host header. The service rejects other hosts and uses secure cookies on HTTPS. Supply SMTP_HOST, SMTP_PORT, MAIL_FROM and optional SMTP_USER and SMTP_PASSWORD for STARTTLS delivery. Enable ALLOW_SIGNUP only after testing verification, rate limits and abuse handling. Use a fresh database for deployment, since local development accounts are automatically verified. Account sessions last seven days. Reset and verification links expire in 30 minutes. Rotate credentials after a compromise and revoke API keys separately.

Source limits use the direct peer by default. Behind a proxy, apply edge limits per real client too. The default per-minute limits are 20 authentication attempts, 120 creation requests and 1,200 redirects. Bulk counts as one request. Redis supplies shared counters. On cache failure limits fall back to process-local memory. Keep request bodies under 512 KiB. Disable full request URL, secret and header logging.

## Upgrades and recovery

Take a consistent, access-controlled backup before upgrading. For Compose PostgreSQL a sample backup is `docker compose exec -T db pg_dump -U linkiq -Fc linkiq > backup.dump`. Test a restore into an empty, isolated database using `pg_restore --exit-on-error --no-owner -d DATABASE backup.dump`. Check record counts and representative redirects before cutover. For local SQLite stop the app and copy the closed database. Protect backups like live data.

Fresh databases use `alembic upgrade head`. With the original unversioned urls table, check that created_at is populated and APP_TTL_MINUTES matches the original policy. Rehearse on a copy. Run `alembic -x legacy_ttl=reviewed upgrade head` to explicitly derive expiration from creation time. Existing codes keep their IDs and remain ownerless. Destinations must still pass current validation. Ownership must be established separately before granting management access. Do not run the legacy cleanup command from an old checkout after upgrading.

For rollback, stop writers, restore the pre-upgrade backup into a separate database, point the matching previous application version at the restore, then check health and redirects. Changes after the backup need reconciliation. **Downgrading to base drops application tables**, including migrated links. Only use that path on disposable test data.

## Routing and measurement

The database is authoritative for status, expiration, password and revision. Redis caches routing payloads for up to 60 seconds under revision-specific keys. Every request reads the database guard. The previous revision becomes unreachable after mutation. Database failures fail closed. No network lookup or page fetch is performed for destinations. Checks on literal addresses cannot establish where a DNS name resolves.

Country defaults to Unknown. Only configure COUNTRY_PROXY with the direct address of a trusted proxy that replaces any incoming X-Country header with its own two-letter uppercase code. Device, browser and bot classification are heuristic. No raw user agent, referrer path or IP address goes into analytics.

By default weighted variants are randomized per request. Configure a high-entropy ASSIGNMENT_SECRET only when permitted to set a seven-day first-party assignment cookie. A keyed hash of the token, link ID and revision then makes assignment repeatable. Editing the link starts a new revision. Only enable track_conversions for destinations you control, with appropriate disclosure. It appends an opaque liq_event ID to eligible variant redirects. Avoid recording these query strings in logs. Submit the ID from a trusted backend to POST /api/v1/conversions with a write-scoped Bearer key and a JSON body containing event_id and a unique conversion_id. A single conversion per exposure is allowed within ATTRIBUTION_DAYS. A recently queued exposure may initially return 404. Retry after the worker catches up. Duplicate submissions return 409. Reports group results by exposure time. Small samples are uncertain. No automatic winner is chosen.

## Events, retention and review

Click capture starts after the response. A crash before handoff can lose a click. With EVENT_WORKER disabled the background task writes events and hourly counters directly. With it enabled, run `python -m app.commands.worker`. The worker consumes pending_events in batches and commits deduplicated events, rollups and queue removal together. PostgreSQL consumers skip locked rows. Five failed attempts leave a dead letter in pending_events. Inspect and correct the underlying issue, then reset attempts and retry_at for affected IDs. Queue admission uses a count check and can exceed QUEUE_LIMIT briefly under concurrency. Analytics dates use half-open UTC intervals. Set ANALYTICS=false to disable new collection.

Run `python -m app.commands.cleanup --dry-run --batch-size 500` to preview a batch. Omit --dry-run to apply. Compose runs a batch hourly. Expired records lose destination and metadata on cleanup and retain their codes. Deletion clears destination data immediately. Raw and queued events default to 30 days, hourly buckets and conversions to 365 days, reports to 90 days. Review these values for the deployment. Account deletion and backups require operator handling.

Set MODERATOR_EMAIL to an explicitly authorized verified account. Moderators can inspect reports, block or unblock links and record reasons. Lexical flags open review reports. A flag alone never blocks a redirect. Owners cannot clear a moderator block. For appeal submit another report with the code and context. Avoid secrets in reports.

Monitor /health/live and /health/ready. A moderator session can access /api/v1/metrics for per-process counters and queue depth, lag and dead letters. Watch for lag above 60 seconds, drops, database errors, Redis failures, disk growth, certificate expiration and failed backups. Restarting a process resets its counters.
