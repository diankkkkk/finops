"""Use case registration service -- CRUD on registered_use_cases in Lakebase."""

from __future__ import annotations

from ..core import LakebaseClient
from ..models import UseCaseIn, UseCaseOut


def list_use_cases(db: LakebaseClient) -> list[UseCaseOut]:
    rows = db.execute("""
        SELECT id, name, description, source_catalog, source_schema, source_table,
               verbosity, prompt_guide, display_name,
               COALESCE(process_path, ARRAY[name]) AS process_path,
               business_key_attribute, trace_tag_key, trace_tag_value, created_at, updated_at
        FROM agent_ledger_pg.registered_use_cases
        ORDER BY created_at
    """)
    return [UseCaseOut(**r) for r in rows]


def create_use_case(db: LakebaseClient, data: UseCaseIn) -> UseCaseOut:
    rows = db.execute("""
        INSERT INTO agent_ledger_pg.registered_use_cases
            (name, description, source_catalog, source_schema, source_table, verbosity, prompt_guide,
             display_name, process_path, business_key_attribute, trace_tag_key, trace_tag_value)
        VALUES (%(name)s, %(description)s, %(source_catalog)s, %(source_schema)s,
                %(source_table)s, %(verbosity)s, %(prompt_guide)s,
                %(display_name)s, %(process_path)s, %(business_key_attribute)s,
                %(trace_tag_key)s, %(trace_tag_value)s)
        RETURNING id, name, description, source_catalog, source_schema, source_table,
                  verbosity, prompt_guide, display_name,
                  COALESCE(process_path, ARRAY[name]) AS process_path,
                  business_key_attribute, trace_tag_key, trace_tag_value, created_at, updated_at
    """, data.model_dump())
    return UseCaseOut(**rows[0])


def update_use_case(db: LakebaseClient, use_case_id: int, data: UseCaseIn) -> UseCaseOut | None:
    rows = db.execute("""
        UPDATE agent_ledger_pg.registered_use_cases
        SET name = %(name)s, description = %(description)s,
            source_catalog = %(source_catalog)s, source_schema = %(source_schema)s,
            source_table = %(source_table)s, verbosity = %(verbosity)s,
            prompt_guide = %(prompt_guide)s, display_name = %(display_name)s,
            process_path = %(process_path)s, business_key_attribute = %(business_key_attribute)s,
            trace_tag_key = %(trace_tag_key)s,
            trace_tag_value = %(trace_tag_value)s,
            updated_at = now()
        WHERE id = %(id)s
        RETURNING id, name, description, source_catalog, source_schema, source_table,
                  verbosity, prompt_guide, display_name,
                  COALESCE(process_path, ARRAY[name]) AS process_path,
                  business_key_attribute, trace_tag_key, trace_tag_value, created_at, updated_at
    """, {**data.model_dump(), "id": use_case_id})
    if not rows:
        return None
    return UseCaseOut(**rows[0])


def delete_use_case(db: LakebaseClient, use_case_id: int) -> bool:
    count = db.execute_write("""
        DELETE FROM agent_ledger_pg.registered_use_cases WHERE id = %s
    """, (use_case_id,))
    return count > 0
