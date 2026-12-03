#!/usr/bin/env python3
"""Run a tokenized .sql file on Databricks job compute.

Substitutes {{SCHEMA_FQN}} with --schema-fqn, splits on ';' (respecting single-
quoted string literals and -- line comments), and executes each statement via
spark.sql. Used by the meridian_wealth_demo_setup / _teardown bundle jobs.
"""
import argparse
from pyspark.sql import SparkSession


def split_sql(sql: str) -> list[str]:
    stmts, buf = [], []
    i, n, in_str = 0, len(sql), False
    while i < n:
        c = sql[i]
        if in_str:
            buf.append(c)
            if c == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    buf.append("'"); i += 2; continue
                in_str = False
            i += 1; continue
        if c == "'":
            in_str = True; buf.append(c); i += 1; continue
        if c == "-" and i + 1 < n and sql[i + 1] == "-":
            j = sql.find("\n", i)
            j = n if j == -1 else j
            buf.append(sql[i:j]); i = j; continue
        if c == ";":
            s = "".join(buf).strip()
            if s:
                stmts.append(s)
            buf = []; i += 1; continue
        buf.append(c); i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)

    def meaningful(s: str) -> bool:
        return any(
            l.strip() and not l.strip().startswith("--") for l in s.splitlines()
        )

    return [s for s in stmts if meaningful(s)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sql-file", required=True)
    ap.add_argument("--schema-fqn", required=True)
    args = ap.parse_args()
    with open(args.sql_file, "r", encoding="utf-8") as f:
        sql = f.read().replace("{{SCHEMA_FQN}}", args.schema_fqn)
    spark = SparkSession.builder.getOrCreate()
    stmts = split_sql(sql)
    print(f"executing {len(stmts)} statements against {args.schema_fqn}")
    for k, stmt in enumerate(stmts, 1):
        print(f"[{k}/{len(stmts)}] {stmt.splitlines()[0][:80]}")
        spark.sql(stmt)
    print("done")


if __name__ == "__main__":
    main()
