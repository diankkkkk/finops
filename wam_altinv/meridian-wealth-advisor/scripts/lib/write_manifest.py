#!/usr/bin/env python3
"""Write resources/demo_snapshot/manifest.json: table list, per-file SHA-256,
and (best-effort) parquet presence. Row counts are read from parquet via a
lightweight scan if pyarrow is available, else omitted. Deterministic ordering."""
import hashlib, json, os, sys

snap, org = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()

def walk_files(root):
    out = {}
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            fp = os.path.join(dp, fn)
            out[os.path.relpath(fp, snap)] = sha256(fp)
    return dict(sorted(out.items()))

tables = []
tp = os.path.join(snap, "tables.txt")
if os.path.exists(tp):
    tables = [l.strip() for l in open(tp) if l.strip()]

row_counts = {}
try:
    import pyarrow.parquet as pq  # optional
    for t in tables:
        d = os.path.join(snap, "parquet", t)
        n = 0
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.endswith(".parquet"):
                    n += pq.ParquetFile(os.path.join(d, fn)).metadata.num_rows
        row_counts[t] = n
except Exception:
    pass  # row counts are a nicety, not required

manifest = {
    "source_org_id": org,
    "table_count": len(tables),
    "tables": sorted(tables),
    "row_counts": row_counts,
    "checksums": walk_files(snap),
}
with open(os.path.join(snap, "manifest.json"), "w") as f:
    json.dump(manifest, f, indent=2, sort_keys=True)
    f.write("\n")
print(f"  manifest: {len(tables)} tables, {len(manifest['checksums'])} files")
