"""The gate 1 scoring endpoint `fraud-demo-scoring`, as the app service principal (`CAN_QUERY`)."""

from __future__ import annotations

from typing import Any


class ScoringEndpoint:
    def __init__(self, client: Any, name: str):
        self._endpoints, self.name = client.serving_endpoints, name
        # A route-optimized endpoint refuses the workspace query route ("This is a route-optimized endpoint",
        # live 10/23 on inject-next); the SDK's data-plane client resolves its URL and token itself.
        self._data_plane = getattr(client, "serving_endpoints_data_plane", None)
        self._route_optimized: bool | None = None

    def _optimized(self) -> bool:
        if self._route_optimized is None:
            ep = self._endpoints.get(self.name)
            self._route_optimized = bool(getattr(ep, "route_optimized", False)
                                         or getattr(ep, "data_plane_info", None))
        return self._route_optimized

    def state(self) -> str:
        """`READY` or `NOT_READY` (the endpoint's `state.ready`), `UNKNOWN` if the endpoint reports none."""
        ep = self._endpoints.get(self.name)
        ready = ep.state.ready if ep.state is not None else None
        return ready.value if ready is not None else "UNKNOWN"

    def score(self, request: dict[str, Any]) -> dict[str, Any]:
        """One `dataframe_records` request in, its `predictions` entry out, as served (nested, or the R7
        JSON-string shape; `ScoringResponse` accepts both). The response is the endpoint's, never predicted."""
        if self._data_plane is not None and self._optimized():
            res = self._data_plane.query(name=self.name, dataframe_records=[request])
        else:
            res = self._endpoints.query(name=self.name, dataframe_records=[request])
        predictions = res.predictions or []
        if len(predictions) != 1:
            raise RuntimeError(f"{self.name} returned {len(predictions)} predictions for one request")
        return dict(predictions[0])
