-- ============================================================================
-- AWM Advisor — Idempotent demo teardown
-- ============================================================================
-- Removes everything setup.sql creates. Safe to re-run: every statement uses
-- IF EXISTS, so tearing down an already-empty workspace is a no-op.
--
-- Teardown drops ONLY the configured demo schema ({{SCHEMA_FQN}} / deploy config)
-- — the catalog is left intact because it is shared with other schemas/projects
-- in this workspace. Do NOT add a `DROP CATALOG` here; it would destroy
-- unrelated data.
-- ============================================================================

DROP SCHEMA IF EXISTS {{SCHEMA_FQN}} CASCADE;
