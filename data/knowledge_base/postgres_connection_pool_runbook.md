# PostgreSQL Connection Pool Exhaustion Runbook

## Symptoms
- Application services such as `payment-service` log `Database connection timeout after 5000ms`.
- Warnings or critical alerts indicate `Connection pool exhausted (active=50/50)`.
- Downstream checkout or transaction workers open circuit breakers due to database latency.

## Common Root Causes
1. Long-running uncommitted transactions holding pool connections open.
2. Sudden traffic bursts exceeding SQLAlchemy `pool_size + max_overflow` limits.
3. Missing database connection timeouts or leaked sessions in async request handlers.
4. Primary PostgreSQL CPU/IO saturation causing query execution stalls.

## Diagnostic Steps
1. Inspect active PostgreSQL connections via `pg_stat_activity` for `idle in transaction` sessions.
2. Check application `pool_size`, `max_overflow`, and `pool_timeout` configuration values.
3. Correlate spike timestamps against recent deployments or batch jobs.

## Remediation Actions
- Terminate stuck `idle in transaction` sessions older than 5 minutes after verifying safety.
- Enable `pool_pre_ping=True` and enforce statement timeouts (`statement_timeout`).
- Temporarily scale read-only traffic or increase PgBouncer transaction pool capacity.
