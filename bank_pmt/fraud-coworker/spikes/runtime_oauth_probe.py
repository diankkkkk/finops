"""Probe: how can a job mint a data-plane token for the route-optimized endpoint?

Run as a spark_python_task: --root <bundle files> --endpoint <name>. Prints PROBE {json} lines with
status codes and error bodies only; never a token.
"""
import json
import sys

import requests


def main():
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    sys.path.insert(0, args["--root"])
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    host = w.config.host
    pat = w.config.authenticate()["Authorization"].split(" ", 1)[1]
    q = w.serving_endpoints.get(args["--endpoint"]).data_plane_info.query_info
    print("PROBE", json.dumps({"auth_type": w.config.auth_type, "pat_prefix": pat[:4]}))

    def exchange(name, **extra):
        data = {"grant_type": "urn:ietf:params:oauth:grant-type:token-exchange", "subject_token": pat,
                "subject_token_type": "urn:databricks:params:oauth:token-type:personal-access-token",
                "requested_token_type": "urn:ietf:params:oauth:token-type:access_token", **extra}
        r = requests.post(f"{host}/oidc/v1/token", data=data, timeout=30)
        out = {"variant": name, "status": r.status_code}
        tok = None
        if r.status_code == 200:
            tok = r.json().get("access_token")
        else:
            out["body"] = r.text[:400]
        if tok:
            s = requests.post(q.endpoint_url, json={"dataframe_records": [{"authorization_id": 0}]},
                              headers={"Authorization": f"Bearer {tok}"}, timeout=60)
            out["query_status"] = s.status_code
            out["query_body"] = s.text[:200] if s.status_code in (401, 403) else ""
        print("PROBE", json.dumps(out))
        return tok

    from src.gates.endpoint_client import EndpointClient
    c = EndpointClient(w, args["--endpoint"])
    status, _ = c.query([{"authorization_id": 0}], timeout=60)
    print("PROBE", json.dumps({"variant": "EndpointClient", "status": status, "expiry_in_s": round(c._expiry - __import__("time").time())}))

main()
