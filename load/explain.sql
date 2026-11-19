\set ON_ERROR_STOP on
\pset pager off
SET search_path TO ivan_tikhonov;
SET TIME ZONE 'Europe/Moscow';

\echo 'LIST PAGE'
EXPLAIN (ANALYZE, BUFFERS)
SELECT b.*, s.*, sp.*, sv.*, u.*
FROM bookings b
JOIN slots s ON s.id=b.slot_id
JOIN specialists sp ON sp.id=s.specialist_id
JOIN services sv ON sv.id=b.service_id
JOIN users u ON u.id=b.client_id
ORDER BY s.starts_at DESC, b.id DESC LIMIT 20 OFFSET 0;

\echo 'LIST COUNT'
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*)
FROM bookings b
JOIN slots s ON s.id=b.slot_id
JOIN specialists sp ON sp.id=s.specialist_id
JOIN services sv ON sv.id=b.service_id
JOIN users u ON u.id=b.client_id;

\echo 'FREE PAGE'
EXPLAIN (ANALYZE, BUFFERS)
SELECT s.id, s.specialist_id, s.starts_at, s.ends_at, sp.full_name, sp.specialty
FROM slots s JOIN specialists sp ON sp.id=s.specialist_id
WHERE sp.specialty='Терапевт'
 AND s.ends_at-s.starts_at >= make_interval(mins => 30)
 AND s.starts_at >= timestamptz '2026-10-12 00:00:00+03'
 AND s.starts_at < timestamptz '2026-10-19 00:00:00+03'
 AND NOT EXISTS (SELECT 1 FROM bookings b WHERE b.slot_id=s.id AND b.status='active')
ORDER BY s.starts_at, s.id LIMIT 20 OFFSET 0;

\echo 'FREE COUNT'
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*)
FROM slots s JOIN specialists sp ON sp.id=s.specialist_id
WHERE sp.specialty='Терапевт'
 AND s.ends_at-s.starts_at >= make_interval(mins => 30)
 AND s.starts_at >= timestamptz '2026-10-12 00:00:00+03'
 AND s.starts_at < timestamptz '2026-10-19 00:00:00+03'
 AND NOT EXISTS (SELECT 1 FROM bookings b WHERE b.slot_id=s.id AND b.status='active');

\echo 'SUMMARY MINUTES'
EXPLAIN (ANALYZE, BUFFERS)
SELECT sp.id, sp.full_name, sp.specialty,
 coalesce(sum(extract(epoch FROM s.ends_at-s.starts_at)/60),0)::bigint AS slot_minutes,
 coalesce(sum(extract(epoch FROM s.ends_at-s.starts_at)/60) FILTER (WHERE b.id IS NOT NULL),0)::bigint AS booked_minutes
FROM specialists sp
LEFT JOIN slots s ON s.specialist_id=sp.id
 AND s.starts_at >= timestamptz '2026-09-01 00:00:00+03'
 AND s.starts_at < timestamptz '2026-10-01 00:00:00+03'
LEFT JOIN bookings b ON b.slot_id=s.id AND b.status='active'
GROUP BY sp.id, sp.full_name, sp.specialty ORDER BY sp.id;

\echo 'SUMMARY COUNTS'
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*), count(*) FILTER (WHERE b.status='cancelled')
FROM bookings b JOIN slots s ON s.id=b.slot_id
WHERE s.starts_at >= timestamptz '2026-09-01 00:00:00+03'
 AND s.starts_at < timestamptz '2026-10-01 00:00:00+03';

\echo 'TABLE AND INDEX SIZES'
SELECT relname, pg_size_pretty(pg_relation_size(relid)) AS table_size,
 pg_size_pretty(pg_indexes_size(relid)) AS indexes_size
FROM pg_stat_user_tables WHERE schemaname='ivan_tikhonov' ORDER BY relname;
