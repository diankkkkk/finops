#!/usr/bin/env python3
"""Materialize deploy-time tokens into shipped-as-source files.

The primary token is {{SCHEMA_FQN}} -> <catalog>.<schema>, so committed source
stays schema-agnostic while each deployed instance gets its own fully-qualified
table references. Additional `--token NAME=VALUE` pairs substitute {{NAME}} ->
VALUE (used for the Tech Stack deep-link VITE_* values in app.yaml, so no real
workspace URL or resource ID is checked in). Pure text substitution —
idempotent, no SQL parsing.

Usage:
  python3 scripts/materialize_schema.py --catalog demo --schema wealth_advisor FILE [FILE ...]
  python3 scripts/materialize_schema.py --catalog demo --schema wa \
      --token TECHSTACK_GENIE_SPACE_ID=01ef... --token TECHSTACK_ORG_ID=123 app.yaml
"""
import argparse

TOKEN = "{{SCHEMA_FQN}}"


def materialize(text: str, catalog: str, schema: str, tokens: dict[str, str]) -> str:
    text = text.replace(TOKEN, f"{catalog}.{schema}")
    for name, value in tokens.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--schema", required=True)
    ap.add_argument(
        "--token",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="Substitute {{NAME}} with VALUE (repeatable). VALUE may be empty.",
    )
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    tokens: dict[str, str] = {}
    for pair in args.token:
        name, sep, value = pair.partition("=")
        if not sep:
            ap.error(f"--token expects NAME=VALUE, got {pair!r}")
        tokens[name] = value
    for path in args.files:
        with open(path, "r", encoding="utf-8") as f:
            src = f.read()
        out = materialize(src, args.catalog, args.schema, tokens)
        with open(path, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"materialized {path}")


if __name__ == "__main__":
    main()
