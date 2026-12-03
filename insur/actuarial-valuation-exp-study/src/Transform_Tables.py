# Databricks notebook source
dbutils.widgets.text('catalog', '')
dbutils.widgets.text('schema', '')
dbutils.widgets.text('source_data_path', '')
catalog = dbutils.widgets.get('catalog')
schema = dbutils.widgets.get('schema')
assert catalog and schema, 'catalog and schema job parameters are required'
volume_path = dbutils.widgets.get('source_data_path').rstrip('/') or f'/Volumes/{catalog}/{schema}/source_data'
dst_schema = f'{catalog}.{schema}'

# COMMAND ----------

from pyspark.sql.functions import col, sum as spark_sum
from pyspark.sql.window import Window

# Load the 'va_disc_fac' table
df_df = spark.table(f"{dst_schema}.va_disc_fac")

# Load the 'va_payoff_seriatim' table
payoff_df = spark.table(f"{dst_schema}.va_payoff_seriatim")

# Multiply each column in payoff_df with corresponding column in df_df
multiplied_df = payoff_df.select(
    'rwpath', 'recordID',
    *[(col(c) * df_df.select(col(c)).first()[0]).alias(c) for c in payoff_df.columns if c in df_df.columns and c != 'rwpath']
)

# Sum all columns that start with 'pv'
sum_pv_columns = [col(c) for c in multiplied_df.columns if c.startswith('T')]
multiplied_df = multiplied_df.withColumn('sumPV', sum(sum_pv_columns))

# COMMAND ----------

from pyspark.sql.functions import expr, regexp_replace, col

df_df = spark.table(f"{dst_schema}.va_disc_fac")

# Unpivot the dataframe
unpivot_expr = "stack({0}, {1}) as (T, Value)".format(
    len(df_df.columns) - 1,
    ', '.join([f"'{col}', {col}" for col in df_df.columns if col != 'rwpath'])
)

df_long_df = (df_df.select('rwpath', expr(unpivot_expr))
                   .withColumn('Month', regexp_replace(col('T'), 'T', '').cast('integer'))
                   .drop('T', 'rwpath')
                   .withColumnRenamed('Value', 'DiscFactor')
                   .select('Month', 'DiscFactor'))
df_long_df.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.' + 'va_disc_fac_long')

# COMMAND ----------

pv_df = multiplied_df.select('rwpath', 'recordID', 'sumPV') \
                     .groupBy('recordID') \
                     .pivot('rwpath') \
                     .sum('sumPV')

pv_df.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.' + 'va_pv_seriatim')

# COMMAND ----------

pv_df = multiplied_df.select('rwpath', 'recordID', 'sumPV')
pv_df.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.' + 'va_pv_seriatim_long')

