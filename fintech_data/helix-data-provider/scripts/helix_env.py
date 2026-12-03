# /// script
# requires-python = ">=3.10"
# dependencies = ["databricks-sdk==0.146.0"]
# ///
"""Shared config for Helix setup / deploy / smoke / teardown.

Reads helix.config.env (or $HELIX_CONFIG), resolves the workspace facts that must never be
hardcoded (host, workspace id, current user, app service principal, Lakebase host) from the CLI
profile, and:

  exports              print `export KEY=value` lines for the shell scripts (incl. NEXT_PUBLIC_*)
  app-yaml OUT         render app.yaml.template -> OUT
  set KEY VALUE        add/replace KEY=VALUE in the config file (setup.sh records new IDs this way)

Usage: uv run -q scripts/helix_env.py <command> [...]
"""
from __future__ import annotations

import os
import re
import shlex
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ.get("HELIX_CONFIG", ROOT / "helix.config.env"))
REQUIRED = ["HELIX_PROFILE", "HELIX_WAREHOUSE_ID", "HELIX_CATALOG", "HELIX_SCHEMA", "HELIX_APP_NAME"]
DEFAULTS = {"HELIX_FM_ENDPOINT": "databricks-claude-sonnet-4-6", "HELIX_VS_ENDPOINT": "helix_endpoint",
            "HELIX_LAKEBASE_INSTANCE": "", "HELIX_ASSET_FOLDER": ""}
# Use-case ids in src/lib/use-cases.ts -> config key suffix.
USE_CASES = ["BOND_RISK", "EQUITY_MARKETS", "STRESS_TESTING", "RESEARCH"]


def read_config() -> dict[str, str]:
    if not CONFIG.exists():
        sys.exit(f"✗ {CONFIG} not found. Copy helix.config.example.env to it and fill it in.")
    cfg = dict(DEFAULTS)
    for line in CONFIG.read_text().splitlines():
        m = re.match(r"\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$", line)
        if m and not line.lstrip().startswith("#"):
            cfg[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    for k in list(cfg):  # explicit env wins (handy for one-off overrides)
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    bad = [k for k in REQUIRED if not cfg.get(k) or cfg[k].startswith("your-")]
    if bad:
        sys.exit(f"✗ fill in {', '.join(bad)} in {CONFIG}")
    for k in ("HELIX_CATALOG", "HELIX_SCHEMA"):
        if not re.fullmatch(r"[A-Za-z0-9_]+", cfg[k]):
            sys.exit(f"✗ {k} must be a plain Unity Catalog name, got {cfg[k]!r}")
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,29}", cfg["HELIX_APP_NAME"]):
        sys.exit("✗ HELIX_APP_NAME: lowercase letters, digits, hyphens; starts with a letter; <= 30 chars")
    return cfg


def resolve(cfg: dict[str, str]) -> dict[str, str]:
    """Add workspace facts from the CLI profile. Missing app / Lakebase are fine (setup creates them)."""
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient(profile=cfg["HELIX_PROFILE"])
    out = dict(cfg)
    out["HELIX_HOST"] = w.config.host.rstrip("/")
    out["HELIX_WORKSPACE_ID"] = str(w.get_workspace_id())
    out["HELIX_USER"] = w.current_user.me().user_name
    out.setdefault("HELIX_APP_SP", "")
    out.setdefault("HELIX_LAKEBASE_HOST", "")
    try:
        out["HELIX_APP_SP"] = w.apps.get(cfg["HELIX_APP_NAME"]).service_principal_client_id or ""
    except Exception:  # noqa: BLE001 - app not created yet
        pass
    if cfg.get("HELIX_LAKEBASE_INSTANCE"):
        try:
            out["HELIX_LAKEBASE_HOST"] = w.database.get_database_instance(cfg["HELIX_LAKEBASE_INSTANCE"]).read_write_dns or ""
        except Exception:  # noqa: BLE001 - instance not created yet
            pass
    if not out.get("HELIX_ASSET_FOLDER"):
        # One folder per install for its Genie spaces + dashboards: names must be unique in a folder.
        out["HELIX_ASSET_FOLDER"] = f"/Workspace/Users/{out['HELIX_USER']}/helix-assets/{cfg['HELIX_APP_NAME']}"
    return out


def exports(env: dict[str, str]) -> str:
    lines = [f"export {k}={shlex.quote(v)}" for k, v in sorted(env.items()) if k.startswith("HELIX_")]
    # Build-time (client bundle) values. Next.js inlines NEXT_PUBLIC_* at build, so deploy.sh must
    # export these before `pnpm run build`.
    pub = {
        "NEXT_PUBLIC_DATABRICKS_HOST": env["HELIX_HOST"],
        "NEXT_PUBLIC_DATABRICKS_WORKSPACE_ID": env["HELIX_WORKSPACE_ID"],
        "NEXT_PUBLIC_DATABRICKS_DEFAULT_CATALOG": env["HELIX_CATALOG"],
        "NEXT_PUBLIC_DATABRICKS_DEFAULT_SCHEMA": env["HELIX_SCHEMA"],
    }
    for uc in USE_CASES:
        for kind in ("GENIE", "DASHBOARD"):
            pub[f"NEXT_PUBLIC_HELIX_{kind}_{uc}"] = env.get(f"HELIX_{kind}_{uc}", "")
    lines += [f"export {k}={shlex.quote(v)}" for k, v in pub.items()]
    return "\n".join(lines)


def render_app_yaml(env: dict[str, str], out: Path) -> None:
    tpl = string.Template((ROOT / "app.yaml.template").read_text())
    try:
        out.write_text(tpl.substitute(env))
    except KeyError as e:
        sys.exit(f"✗ app.yaml.template needs {e} (not in config or resolvable from the profile)")


def set_key(key: str, value: str) -> None:
    text = CONFIG.read_text() if CONFIG.exists() else ""
    line = f"{key}={value}"
    if re.search(rf"^{re.escape(key)}=.*$", text, re.M):
        text = re.sub(rf"^{re.escape(key)}=.*$", line, text, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n" + line + "\n"
    CONFIG.write_text(text)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "set":
        set_key(sys.argv[2], sys.argv[3])
        return
    env = resolve(read_config())
    if cmd == "exports":
        print(exports(env))
    elif cmd == "app-yaml":
        render_app_yaml(env, Path(sys.argv[2]))
    else:
        sys.exit(f"unknown command {cmd!r}\n{__doc__}")


if __name__ == "__main__":
    main()
