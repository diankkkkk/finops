# Databricks notebook source
from random import random
from time import sleep

sleep_duration = (random() * 10 + 5)
sleep(sleep_duration)
print(sleep_duration)

# COMMAND ----------

dbutils.widgets.text('catalog', '')
dbutils.widgets.text('schema', '')
catalog = dbutils.widgets.get('catalog')
schema = dbutils.widgets.get('schema')
assert catalog and schema, 'catalog and schema job parameters are required'
inforce_table = f'{catalog}.{schema}.va_inforce'

# COMMAND ----------

display(spark.sql(f"SELECT * FROM {inforce_table}"))

# COMMAND ----------

spark.sql(f"""
with mbrp as
(SELECT * FROM {inforce_table} VERSION AS OF 0 WHERE productType='MBRP')

insert into {inforce_table}
select * from mbrp
""")

# COMMAND ----------

display(spark.sql(f"SELECT COUNT(*) FROM {inforce_table}"))
