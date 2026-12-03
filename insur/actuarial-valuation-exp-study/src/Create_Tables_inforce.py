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

file_name = '/inforce_9550.csv'
table_name = 'va_inforce'
data = spark.read.format('csv').options(header='true', inferSchema='true').load(volume_path + file_name)

# COMMAND ----------

from pyspark.sql.functions import col, to_date, date_add, expr

# Assuming the integer column is named 'int_column' and represents Unix timestamps
data = (data.withColumn('issueDate', expr("date_add(to_date('1899-12-30'), cast(`issueDate` as int))"))
        .withColumn('matDate', expr("date_add(to_date('1899-12-30'), cast(`matDate` as int))"))
        .withColumn('birthDate', expr("date_add(to_date('1899-12-30'), cast(`birthDate` as int))"))
        .withColumn('currentDate', expr("date_add(to_date('1899-12-30'), cast(`currentDate` as int))"))
        .drop(*['FundNum'+str(n) for n in range(1, 11)])
        )
for col in data.columns:
    if col.startswith('FundValue'):
        new_col_name = col.replace('FundValue', 'Fund')
        data = data.withColumnRenamed(col, new_col_name)

# COMMAND ----------

from pyspark.sql.functions import regexp_replace, col

fund_fee_columns = [c for c in data.columns if c.startswith('FundFee')]
selected_data = data.select(*fund_fee_columns).limit(1)

fee_df = (selected_data.selectExpr(
    "stack({0}, {1}) as (FundNum, Value)"
    .format(len(fund_fee_columns), ', '.join(f"'{c}', {c}" for c in fund_fee_columns)))
    .withColumn('FundNum', regexp_replace(col('FundNum'), 'FundFee', 'Fund'))
)


# COMMAND ----------

data = data.drop(*['FundFee'+str(n) for n in range(1, 11)])

# COMMAND ----------

data.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.' + table_name)
fee_df.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.' + 'va_fund_fee')

# COMMAND ----------

from pyspark.sql.functions import col, to_date, date_add, expr

table_name = 'va_payoff_seriatim'

if spark.catalog.tableExists(dst_schema + '.' + table_name):
  spark.sql(f"DELETE FROM {dst_schema}.{table_name}")

file_list = ['/payoff_pol1_pol1000.csv', '/payoff_pol1001_pol2000.csv', '/payoff_pol2001_pol3000.csv',
             '/payoff_pol3001_pol4000.csv', '/payoff_pol4001_pol5000.csv', '/payoff_pol5001_pol6000.csv',
             '/payoff_pol6001_pol7000.csv', '/payoff_pol7001_pol8000.csv', '/payoff_pol8001_pol9000.csv',
             '/payoff_pol9001_pol9550.csv']
for file_name in file_list:
  payoff_df = spark.read.format('csv').options(header='true', inferSchema='true').load(volume_path + file_name)
  payoff_df = (payoff_df.filter(col('rwpath') != 'DF')
              .withColumn('rwpath', col('rwpath').cast('integer'))
              .withColumnRenamed(' recordID', 'recordID')
              ) 
  payoff_df.write.format('delta').mode('append').saveAsTable(dst_schema + '.' + table_name)

# COMMAND ----------

df_df = (spark.read.format('csv').options(header='true', inferSchema='true')
              .load(volume_path + '/payoff_pol9001_pol9550.csv')
              .filter(col('rwpath') == 'DF')
              .drop(' recordID')
        )
df_df.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.' + 'va_disc_fac')


