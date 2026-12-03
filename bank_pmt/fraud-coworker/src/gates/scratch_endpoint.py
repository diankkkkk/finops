"""Scratch plant endpoint for the T1, T2 and T4P plants (Design, Planted failures).

`fraud-demo-scoring-plant` serves the same entity and version as the live endpoint, with the
same environment, plus FRAUD_DEMO_PLANT=<mode>. It is deleted in `finally` and the deletion is
verified, so it never survives a gate run. FRAUD_DEMO_PLANT is never set on the live endpoint.
"""
import contextlib
import time

from src.gates import plants

SCRATCH_SUFFIX = "-plant"
READY_TIMEOUT_S = 1800


def _entities(w, source_name, plant, entity_version=None):
    from databricks.sdk.service.serving import ServedEntityInput
    src = w.serving_endpoints.get(source_name).config.served_entities
    out = []
    for e in src:
        env = dict(e.environment_vars or {})
        env[plants.ENV_VAR] = plant
        out.append(ServedEntityInput(entity_name=e.entity_name, entity_version=entity_version or e.entity_version, name=e.name,
                                     workload_size=e.workload_size, scale_to_zero_enabled=False,
                                     environment_vars=env))
    return out


def wait_gone(w, name, timeout_s=300):
    from databricks.sdk.errors import NotFound
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            w.serving_endpoints.get(name)
        except NotFound:
            return True
        time.sleep(5)
    return False


@contextlib.contextmanager
def scratch(w, source_name, plant, report, entity_version=None):
    """Yields the scratch endpoint name. `report` (dict) gets scratch_endpoint_deleted. entity_version
    serves another version of the same entity (the T4P non_champion plant); default: the live one."""
    import datetime as dt

    from databricks.sdk.service.serving import EndpointCoreConfigInput
    name = source_name + SCRATCH_SUFFIX
    report["scratch_endpoint"] = name
    report["scratch_endpoint_deleted"] = False
    try:
        w.serving_endpoints.create_and_wait(
            name=name, route_optimized=True,
            config=EndpointCoreConfigInput(name=name, served_entities=_entities(w, source_name, plant, entity_version)),
            timeout=dt.timedelta(seconds=READY_TIMEOUT_S))
        yield name
    finally:
        try:
            w.serving_endpoints.delete(name)
        except Exception as e:  # noqa: BLE001 - report, then verify below
            print(f"SCRATCH delete {name}: {type(e).__name__}: {e}")
        report["scratch_endpoint_deleted"] = wait_gone(w, name)
        print(f"SCRATCH {name} deleted={report['scratch_endpoint_deleted']}")
