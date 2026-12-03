-- ============================================================================
-- AWM Advisor — Idempotent demo teardown
-- ============================================================================
-- Removes everything setup.sql creates. Safe to re-run: every statement uses
-- IF EXISTS, so tearing down an already-empty workspace is a no-op.
--
-- `ahtsa` is the demo's dedicated catalog (catalog `ahtsa`, schema `awm`).
-- DROP SCHEMA ... CASCADE removes all tables; DROP CATALOG ... CASCADE then
-- removes the catalog itself so no orphans remain. If `ahtsa` is shared with
-- other schemas in your workspace, delete the final DROP CATALOG line and keep
-- only the schema drop.
-- ============================================================================

DROP SCHEMA  IF EXISTS ahtsa.awm CASCADE;
DROP CATALOG IF EXISTS ahtsa CASCADE;
