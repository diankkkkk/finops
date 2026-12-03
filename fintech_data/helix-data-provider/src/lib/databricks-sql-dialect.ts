import { SQLDialect } from "@codemirror/lang-sql";

/**
 * A trimmed Databricks-flavored SQLDialect.
 *
 * `@codemirror/lang-sql`'s default `StandardSQL` dialect dumps every SQL-92/2003
 * reserved word into the completion popup, which buries `equity_universe` under
 * a wall of LANGUAGE / LATERAL / LEADING / LEAVE etc. that analysts never
 * actually use. This dialect keeps the keywords analysts type day-to-day on
 * Databricks SQL plus the built-in functions they reach for first.
 *
 * If a keyword is missing here you can still type it — it just won't pop in
 * autocomplete. Add it to the list below when you notice the gap.
 */

const KEYWORDS = [
  // DML / query shape
  "select", "from", "where", "group", "by", "having", "order", "limit", "offset",
  "qualify", "with", "as", "distinct", "all", "case", "when", "then", "else", "end",
  // Joins
  "join", "inner", "left", "right", "full", "outer", "cross", "on", "using",
  "natural", "lateral",
  // Set ops
  "union", "intersect", "except", "minus",
  // Predicates / operators
  "and", "or", "not", "in", "exists", "between", "like", "ilike", "rlike", "regexp",
  "is", "null", "true", "false", "any", "some", "asc", "desc", "nulls", "first", "last",
  // Window
  "over", "partition", "rows", "range", "preceding", "following", "current", "row",
  "unbounded",
  // DML
  "insert", "into", "values", "update", "set", "delete", "merge", "matched", "source",
  "target", "returning",
  // DDL
  "create", "or", "replace", "table", "view", "schema", "database", "catalog", "function",
  "procedure", "external", "temporary", "temp", "if", "exists", "not", "drop", "alter",
  "add", "column", "rename", "to", "comment", "location", "using", "tblproperties",
  "options", "partitioned", "clustered", "primary", "key", "foreign", "references",
  "constraint", "unique",
  // Common Databricks/Delta keywords
  "stream", "streaming", "live", "materialized", "vacuum", "optimize", "zorder",
  "describe", "explain", "show", "use", "refresh",
  // Misc
  "cast", "try_cast", "extract", "interval", "year", "month", "day", "hour", "minute",
  "second",
].join(" ");

// Pulled from Databricks SQL data types. Showing these in the popup lets users
// land on the right cast/CREATE TABLE column type quickly.
const TYPES = [
  "string", "varchar", "char", "binary",
  "int", "integer", "tinyint", "smallint", "bigint", "long",
  "float", "double", "decimal", "numeric",
  "boolean", "bool",
  "date", "timestamp", "timestamp_ntz", "interval",
  "array", "map", "struct", "variant",
].join(" ");

// The most commonly reached-for built-in functions for analyst workflows. Not
// exhaustive — the goal is signal, not coverage.
const BUILTIN = [
  // Aggregate
  "count", "sum", "avg", "min", "max", "median", "percentile", "percentile_approx",
  "stddev", "variance", "collect_list", "collect_set", "any_value", "approx_count_distinct",
  // Window
  "row_number", "rank", "dense_rank", "lag", "lead", "first_value", "last_value",
  "ntile", "cume_dist", "percent_rank",
  // String
  "concat", "concat_ws", "substring", "substr", "length", "lower", "upper", "trim",
  "ltrim", "rtrim", "replace", "split", "regexp_extract", "regexp_replace", "left",
  "right", "lpad", "rpad", "instr", "locate", "format_string", "format_number",
  // Date/time
  "current_date", "current_timestamp", "now", "date_add", "date_sub", "date_diff",
  "datediff", "date_format", "date_trunc", "year", "quarter", "month", "week",
  "weekofyear", "dayofweek", "dayofmonth", "dayofyear", "hour", "minute", "second",
  "to_date", "to_timestamp", "from_unixtime", "unix_timestamp",
  // Numeric
  "abs", "round", "floor", "ceil", "ceiling", "exp", "ln", "log", "log10", "log2",
  "power", "pow", "sqrt", "mod", "greatest", "least", "sign",
  // Conditional
  "coalesce", "nullif", "nvl", "iff", "if", "ifnull", "isnull", "isnotnull",
  // Collection
  "array", "array_contains", "array_distinct", "array_intersect", "array_union",
  "size", "explode", "explode_outer", "posexplode", "map_keys", "map_values",
  "from_json", "to_json", "get_json_object",
  // Casting / type
  "cast", "try_cast", "typeof",
  // Hash / id
  "hash", "md5", "sha", "sha1", "sha2", "uuid", "monotonically_increasing_id",
].join(" ");

export const DatabricksSQL = SQLDialect.define({
  keywords: KEYWORDS,
  types: TYPES,
  builtin: BUILTIN,
  hashComments: false,
  slashComments: false,
});
