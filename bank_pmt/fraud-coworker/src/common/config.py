"""Job parameters shared by every bundle job. The catalog always comes from the bundle
variable; nothing here names one. `check_catalog` is the R8 guard for the shared metastore.
"""
import argparse


def parser(description):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--catalog-guard", required=True, help="expected catalog (bundle var catalog_guard)")
    ap.add_argument("--allow-catalog-override", action="store_true")
    ap.add_argument("--root", help="bundle file root (${workspace.file_path}); entry scripts read it before imports")
    return ap


def check_catalog(args):
    if args.catalog != args.catalog_guard and not args.allow_catalog_override:
        raise SystemExit(f"refusing catalog {args.catalog!r}: expected {args.catalog_guard!r} (R8)")
    return args.catalog


def table(catalog, schema, name):
    return f"`{catalog}`.`{schema}`.`{name}`"
