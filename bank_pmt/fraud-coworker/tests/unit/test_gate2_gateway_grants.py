"""Demo PRD Rev 3 F8: the fraud-owned AI Gateway model services. EXECUTE only, the app SP on fraud-chat and the agent SP
on fraud-agent; nothing to people; pending (not drift) until each service exists."""

from src.schema.grants import apply_grants as G

CAT = "cat_x"
P = {"catalog": CAT, "app_sp": "app-sp", "agent_sp": "agent-sp", "readers_group": "readers", "approvers_group": "approvers"}


def grants():
    return G.uc_grants(G.render(G.GATEWAY_FILE.read_text(), P))


def test_only_execute_and_only_to_the_two_service_principals():
    g = grants()
    assert {(x.object_type, x.object_key, x.principal, x.privilege) for x in g} == {
        ("MODEL SERVICE", f"{CAT}.fraud_ops.fraud-chat", "app-sp", "EXECUTE"),
        ("MODEL SERVICE", f"{CAT}.fraud_ops.fraud-agent", "agent-sp", "EXECUTE")}


class _Spark:
    """SHOW GRANTS on a model service fails while it does not exist; tables report existence directly."""

    def __init__(self, services=(), tables=()):
        self.services, self.tables = set(services), set(tables)
        self.catalog = self

    def tableExists(self, name):
        return name.replace("`", "") in self.tables

    def functionExists(self, name):
        return False

    def sql(self, stmt):
        name = stmt.split("MODEL SERVICE ", 1)[1].replace("`", "")
        if name not in self.services:
            raise RuntimeError("MODEL_SERVICE_DOES_NOT_EXIST")
        return self

    def collect(self):
        return []


def test_a_service_not_created_yet_is_pending_not_applied():
    text = G.render(G.GATEWAY_FILE.read_text(), P)
    kept, pending = G.split_pending(_Spark(services={f"{CAT}.fraud_ops.fraud-chat"}), text)
    granted = [line for line in kept.splitlines() if line.startswith("GRANT")]
    assert granted == [f"GRANT EXECUTE ON MODEL SERVICE `{CAT}`.`fraud_ops`.`fraud-chat` TO `app-sp`;"]
    assert pending == ["fraud_ops.fraud-agent"]
