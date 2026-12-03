"""Client for the route-optimized scoring endpoint, shared by T1, T2 and the live contract test.

Route-optimized endpoints take OAuth data-plane tokens only. The token is minted in process from
the caller's Databricks auth (the SDK data-plane token exchange) and refreshed before expiry; it
is never written to a file, a job parameter or a log line (NFR-6).
"""
import threading
import time

import requests

from src.serving import contract

REFRESH_MARGIN_S = 300


def token_source(w, url, authorization_details):
    """Data-plane token source for the endpoint URL, from whatever auth `w` carries.

    Local profiles are OAuth: the SDK's data-plane exchange works as is. Job and notebook runtime
    auth is a notebook PAT, which that exchange rejects; there the PAT is exchanged directly for a
    token scoped to the endpoint's authorization details (RFC 8693 token exchange).
    """
    if w.config.auth_type != "runtime":
        return lambda: w.serving_endpoints_data_plane._dpts.token(url, authorization_details)
    from databricks.sdk.oauth import PATOAuthTokenExchange
    src = PATOAuthTokenExchange(
        get_original_token=lambda: w.config.authenticate()["Authorization"].split(" ", 1)[1],
        host=w.config.host, scopes="all-apis", authorization_details=authorization_details)
    return src.token


class EndpointClient:
    def __init__(self, w, name):
        self.w, self.name = w, name
        info = w.serving_endpoints.get(name).data_plane_info
        if info is None or info.query_info is None:
            raise SystemExit(f"endpoint {name} has no data-plane URL (route_optimized off?)")
        self.url, self._authz = info.query_info.endpoint_url, info.query_info.authorization_details
        self._source = token_source(w, self.url, self._authz)
        self._lock, self._token, self._expiry = threading.Lock(), None, 0.0
        self.session = requests.Session()

    def token(self):
        """Bearer token for the data-plane URL, refreshed REFRESH_MARGIN_S before expiry."""
        with self._lock:
            if self._token is None or time.time() > self._expiry - REFRESH_MARGIN_S:
                t = self._source()
                self._token = t.access_token
                self._expiry = t.expiry.timestamp() if t.expiry else time.time() + 3600
            return self._token

    def headers(self):
        return {"Authorization": f"Bearer {self.token()}", "Content-Type": "application/json"}

    def query(self, records, params=None, timeout=30):
        """POST dataframe_records; returns (status_code, decoded predictions or None)."""
        body = {"dataframe_records": records}
        if params:
            body["params"] = params
        r = self.session.post(self.url, json=body, headers=self.headers(), timeout=timeout)
        if r.status_code != 200:
            return r.status_code, None
        preds = r.json().get("predictions", [])
        return 200, [contract.decode(p) for p in preds]
