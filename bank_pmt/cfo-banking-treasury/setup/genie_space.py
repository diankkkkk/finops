#!/usr/bin/env python3
"""Create, update or delete the demo's Genie space from genie_space_export.json.

Resolution order for which space to update:
  1. --space-id / GENIE_SPACE_ID
  2. the space_id recorded in genie_space_export.json — only when targeting the
     default catalog.schema (a scratch schema gets its own scratch space)
  3. otherwise a new space is created (POST /api/2.0/genie/spaces)

When the target catalog/schema differ from the defaults, every table identifier
in the serialized space is remapped so the space queries the target schema.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import (REPO_ROOT, DEFAULT_CATALOG, DEFAULT_SCHEMA,  # noqa: E402
                          api, catalog, schema, warehouse_id)

EXPORT_PATH = os.path.join(REPO_ROOT, "genie_space_export.json")


def _load_export():
    with open(EXPORT_PATH) as f:
        exp = json.load(f)
    ser = exp["serialized_space"]
    if (catalog(), schema()) != (DEFAULT_CATALOG, DEFAULT_SCHEMA):
        prefix, target = "%s.%s." % (DEFAULT_CATALOG, DEFAULT_SCHEMA), "%s.%s." % (catalog(), schema())
        for t in ser["data_sources"]["tables"]:
            t["identifier"] = t["identifier"].replace(prefix, target)
    # the API rejects unsorted table lists
    ser["data_sources"]["tables"].sort(key=lambda t: t["identifier"])
    return exp, ser


def expected_title():
    """Title the space carries for the current target catalog/schema."""
    with open(EXPORT_PATH) as f:
        exp = json.load(f)
    if (catalog(), schema()) == (DEFAULT_CATALOG, DEFAULT_SCHEMA):
        return exp["title"]
    return "%s (%s)" % (exp["title"], schema())


def find_space_by_title(title):
    """Scan the workspace's Genie spaces for an exact title match (or None)."""
    token = None
    while True:
        path = "/api/2.0/genie/spaces?page_size=100"
        if token:
            path += "&page_token=" + token
        r = api("get", path) or {}
        for s in r.get("spaces") or []:
            if s.get("title") == title:
                return s.get("space_id")
        token = r.get("next_page_token")
        if not token:
            return None


def create_or_update(space_id=None):
    """Idempotently apply the exported space definition; returns the space id."""
    exp, ser = _load_export()
    on_default_schema = (catalog(), schema()) == (DEFAULT_CATALOG, DEFAULT_SCHEMA)
    title = exp["title"] if on_default_schema else "%s (%s)" % (exp["title"], schema())
    body = {"title": title, "warehouse_id": warehouse_id(),
            "serialized_space": json.dumps(ser)}

    sid = space_id or os.getenv("GENIE_SPACE_ID") or (exp.get("space_id") if on_default_schema else None)
    if not sid:
        # idempotent re-runs: find the space a previous setup created for this schema
        sid = find_space_by_title(title)
    if sid:
        try:
            api("get", "/api/2.0/genie/spaces/%s" % sid)
        except RuntimeError:
            print("  Genie space %s not found (fresh workspace?) — creating a new one" % sid)
            sid = None
    if sid:
        api("patch", "/api/2.0/genie/spaces/%s" % sid, body)
        print("  Genie space updated: %s (%s)" % (sid, title))
        return sid

    r = api("post", "/api/2.0/genie/spaces", body)
    sid = r.get("space_id")
    print("  Genie space created: %s (%s)" % (sid, title))
    if on_default_schema:
        print("  NOTE: new space id differs from app.yaml's GENIE_SPACE_ID — update it (or the"
              " app's genie-space resource) so the in-app chat targets this space.")
    return sid


def delete(space_id):
    api("delete", "/api/2.0/genie/spaces/%s" % space_id)
    print("  Genie space deleted: %s" % space_id)


if __name__ == "__main__":
    create_or_update(sys.argv[1] if len(sys.argv) > 1 else None)
