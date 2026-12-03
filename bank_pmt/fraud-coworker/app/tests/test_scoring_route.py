"""The app scorer queries a route-optimized endpoint through the SDK data plane (live 10/23: the workspace route
returned "This is a route-optimized endpoint" on inject-next), and a plain endpoint through the workspace route."""
from types import SimpleNamespace

from fraud_false_decline_demo.backend.live.scoring import ScoringEndpoint


class _Plane:
    def __init__(self):
        self.calls = []

    def query(self, *, name, dataframe_records):
        self.calls.append(name)
        return SimpleNamespace(predictions=[{"recommendation": "approve"}])


class _Endpoints(_Plane):
    def __init__(self, optimized):
        super().__init__()
        self.optimized = optimized

    def get(self, name):
        return SimpleNamespace(route_optimized=self.optimized, data_plane_info=None, state=None)


def test_route_optimized_endpoint_uses_the_data_plane():
    eps, plane = _Endpoints(True), _Plane()
    s = ScoringEndpoint(SimpleNamespace(serving_endpoints=eps, serving_endpoints_data_plane=plane), "fraud-demo-scoring")
    assert s.score({"authorization_id": 1}) == {"recommendation": "approve"}
    assert plane.calls == ["fraud-demo-scoring"] and eps.calls == []


def test_plain_endpoint_uses_the_workspace_route():
    eps, plane = _Endpoints(False), _Plane()
    s = ScoringEndpoint(SimpleNamespace(serving_endpoints=eps, serving_endpoints_data_plane=plane), "fraud-demo-scoring")
    s.score({"authorization_id": 1})
    assert eps.calls == ["fraud-demo-scoring"] and plane.calls == []
