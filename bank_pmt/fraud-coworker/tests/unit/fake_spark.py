"""A recording stand-in for SparkSession, enough to drive a job's main() offline (D2-D4).

DataFrames are lazy plans: every transform returns another FakeDF and nothing computes. What the
tests check is the side effects: each spark.sql statement and each write, in order, and which
tables they change. Reads return canned rows per table when a test supplies them.
"""
import re

from pyspark.sql import types as T

WRITE_SQL = re.compile(r"^\s*(?:DELETE\s+FROM|INSERT\s+(?:INTO|OVERWRITE)(?:\s+TABLE)?|MERGE\s+INTO|UPDATE|TRUNCATE\s+TABLE|"
                       r"CREATE\s+(?:OR\s+REPLACE\s+)?TABLE(?:\s+IF\s+NOT\s+EXISTS)?|ALTER\s+TABLE|COMMENT\s+ON\s+TABLE|"
                       r"DROP\s+TABLE(?:\s+IF\s+EXISTS)?)\s+(`[^`]+`\.`[^`]+`\.`[^`]+`)", re.I)


def short(table):
    """`cat`.`fraud`.`score_event` -> fraud.score_event"""
    return ".".join(table.strip("`").split("`.`")[1:])


class Row(dict):
    def __getattr__(self, k):
        return self[k]


class FakeWriter:
    def __init__(self, df):
        self.df = df

    def insertInto(self, table, overwrite=False):
        self.df.spark.log.append(("insertInto", table, self.df))

    def mode(self, *_):
        return self

    def option(self, *_):
        return self

    def saveAsTable(self, table):
        self.df.spark.log.append(("saveAsTable", table, self.df))


class FakeDF:
    def __init__(self, spark, source, columns=(), ops=(), schema=None):
        self.spark, self.source, self._columns, self.ops, self._schema = spark, source, list(columns), list(ops), schema

    def _then(self, op, *args, columns=None):
        return FakeDF(self.spark, self.source, self._columns if columns is None else columns, self.ops + [(op, args)],
                      self._schema)

    @property
    def columns(self):
        return list(self._columns)

    @property
    def schema(self):
        if self._schema is None:
            return T.StructType([T.StructField(c, T.StringType()) for c in self._columns])
        return self._schema

    @property
    def write(self):
        return FakeWriter(self)

    def withColumn(self, name, col):
        return self._then("withColumn", name, col, columns=self._columns + [name])

    def select(self, *cols):
        cols = cols[0] if len(cols) == 1 and isinstance(cols[0], list) else cols
        return self._then("select", *cols, columns=[c if isinstance(c, str) else str(c) for c in cols])

    def join(self, other, on=None, how="inner"):
        merged = self._columns + [c for c in other.columns if c not in self._columns]
        return self._then("join", other, on, how, columns=merged)

    def where(self, cond):
        return self._then("where", str(cond))

    filter = where

    def repartition(self, *a):
        return self._then("repartition", *a)

    def mapInPandas(self, fn, schema):
        self.spark.udfs.append(fn)
        return self._then("mapInPandas", fn, schema)

    def unionByName(self, other):
        return self._then("unionByName", other)

    def distinct(self):
        return self._then("distinct")

    def groupBy(self, *a):
        return self._then("groupBy", *a)

    def agg(self, *a):
        return self._then("agg", *a)

    def alias(self, *_):
        return self

    def _with_rows(self, rows):
        self.spark.rows[self.source] = rows
        return self

    def count(self):
        return self.spark.counts.get(self.source, 0)

    def collect(self):
        return [Row(r) for r in self.spark.rows.get(self.source, [])]

    def first(self):
        rows = self.collect()
        return rows[0] if rows else None

    def toPandas(self):
        import pandas as pd
        return pd.DataFrame(self.spark.rows.get(self.source, []))


class FakeConf:
    def set(self, *_):
        pass


class FakeSpark:
    def __init__(self, schemas=None, rows=None, sql_rows=None, counts=None):
        self.schemas, self.rows, self.sql_rows, self.counts = schemas or {}, rows or {}, sql_rows or {}, counts or {}
        self.log, self.udfs, self.conf = [], [], FakeConf()

    def table(self, name):
        key = short(name)
        schema = self.schemas.get(key)
        cols = [f.name for f in schema] if schema is not None else [c for r in self.rows.get(key, [])[:1] for c in r]
        return FakeDF(self, key, cols, schema=schema)

    def sql(self, stmt):
        self.log.append(("sql", stmt, None))
        for pattern, rows in self.sql_rows.items():
            if re.search(pattern, stmt):
                return FakeDF(self, pattern, list(rows[0]) if rows else [])._with_rows(rows)
        return FakeDF(self, stmt)

    def createDataFrame(self, data, schema=None):
        df = FakeDF(self, "createDataFrame", [f.name for f in schema] if isinstance(schema, T.StructType) else [])
        df.data = data
        return df

    def written(self):
        """Tables changed, in order, as schema.table: SQL writes and DataFrame writes."""
        out = []
        for kind, what, _ in self.log:
            if kind == "sql":
                m = WRITE_SQL.match(what)
                if m:
                    out.append(short(m.group(1)))
            else:
                out.append(short(what))
        return out

    def inserts(self, table):
        return [df for kind, t, df in self.log if kind in ("insertInto", "saveAsTable") and short(t) == table]


class Builder:
    def __init__(self, spark):
        self.spark = spark

    def getOrCreate(self):
        return self.spark


def install(monkeypatch, module, spark):
    """Point module.SparkSession.builder at `spark`."""
    monkeypatch.setattr(module, "SparkSession", type("S", (), {"builder": Builder(spark)}))
