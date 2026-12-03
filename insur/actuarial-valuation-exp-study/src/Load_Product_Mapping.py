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

from pyspark.sql.functions import col, concat, lit

file_name = '/FundMap.csv'
table_name = 'va_fund_map'
data = spark.read.format('csv').options(header='true', inferSchema='true').load(volume_path + file_name)
data = (data.withColumnRenamed('_c0', 'FundNum')
            .withColumnRenamed('1', 'LargeCapEquity')
            .withColumnRenamed('2', 'SmallCapEquity')
            .withColumnRenamed('3', 'IntlEquity')
            .withColumnRenamed('4', 'FixedIncome')
            .withColumnRenamed('5', 'Money')
            .withColumn('FundNum', concat(lit('Fund'), col('FundNum').cast('string'))))
data.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.' + table_name)
# display(data)


# COMMAND ----------

prodct_dict = {'DBRP': 'GMDB with return of premium',
              'DBRU': 'GMDB with annual roll-up',
              'DBSU': 'GMDB with annual ratchet',
              'IBRP': 'GMIB with return of premium',
              'IBRU': 'GMIB with annual roll-up',
              'IBSU': 'GMIB with annual ratchet',
              'MBRP': 'GMMB with return of premium',
              'MBRU': 'GMMB with annual roll-up',
              'MBSU': 'GMMB with annual ratchet',
              'WBRP': 'GMWB with return of premium',
              'WBRU': 'GMWB with annual roll-up',
              'WBSU': 'GMWB with annual ratchet',
              'DBAB': 'GMDB + GMAB with annual ratchet',
              'DBIB': 'GMDB + GMIB with annual ratchet',
              'DBMB': 'GMDB + GMMB with annual ratchet',
              'DBWB': 'GMDB + GMWB with annual ratchet'}

# COMMAND ----------

from pyspark.sql.functions import udf, col, lit
from pyspark.sql.types import StringType

lookup_udf = udf(lambda x: prodct_dict.get(x, 'Unknown'), StringType())
rider_udf = udf(lambda x, r: r in x, StringType())

inforce_df = spark.read.table(dst_schema + '.va_inforce')
products_df = (inforce_df.select('productType').distinct()
                        .withColumn('description', lookup_udf('productType'))
                        .withColumn('GMDB', rider_udf(col('description'), lit('GMDB')))
                        .withColumn('GMIB', rider_udf(col('description'), lit('GMIB')))
                        .withColumn('GMMB', rider_udf(col('description'), lit('GMMB')))
                        .withColumn('GMWB', rider_udf(col('description'), lit('GMWB'))))
products_df.write.format('delta').mode('overwrite').saveAsTable(dst_schema + '.va_products')
display(products_df)

