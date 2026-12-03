# Databricks notebook source
# TripWise demo parameters -- supplied by the DABs bundle / job (defaults = standard demo values).
dbutils.widgets.text("catalog", "financial_services", "UC catalog")
dbutils.widgets.text("schema", "insurance_trip_wise", "UC schema")
dbutils.widgets.text("llm_endpoint", "databricks-meta-llama-3-3-70b-instruct", "AI query LLM endpoint")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
LLM_ENDPOINT = dbutils.widgets.get("llm_endpoint")
# COMMAND ----------
# MAGIC %sql
# MAGIC CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.agg_offer_performance (
# MAGIC     report_date DATE,
# MAGIC     offer_trigger STRING,
# MAGIC     trip_phase STRING,
# MAGIC     product_name STRING,
# MAGIC     offers_shown INT,
# MAGIC     offers_clicked INT,
# MAGIC     offers_converted INT,
# MAGIC     click_rate FLOAT,
# MAGIC     conversion_rate FLOAT,
# MAGIC     avg_driver_score FLOAT,
# MAGIC     total_premium_converted DECIMAL(10,2)
# MAGIC ) USING DELTA
# MAGIC PARTITIONED BY (report_date);
# MAGIC

# COMMAND ----------

# MAGIC %sql
# MAGIC INSERT INTO ${catalog}.${schema}.agg_offer_performance
# MAGIC SELECT
# MAGIC     offer_date AS report_date,
# MAGIC     offer_trigger,
# MAGIC     trip_phase,
# MAGIC     product_name,
# MAGIC     
# MAGIC     -- Offer metrics
# MAGIC     COUNT(*) AS offers_shown,
# MAGIC     SUM(CASE WHEN was_clicked THEN 1 ELSE 0 END) AS offers_clicked,
# MAGIC     SUM(CASE WHEN did_sign_up THEN 1 ELSE 0 END) AS offers_converted,
# MAGIC     
# MAGIC     -- Calculated rates
# MAGIC     ROUND(
# MAGIC         SUM(CASE WHEN was_clicked THEN 1 ELSE 0 END) * 100.0 / 
# MAGIC         NULLIF(COUNT(*), 0), 
# MAGIC         2
# MAGIC     ) AS click_rate,
# MAGIC     
# MAGIC     ROUND(
# MAGIC         SUM(CASE WHEN did_sign_up THEN 1 ELSE 0 END) * 100.0 / 
# MAGIC         NULLIF(COUNT(*), 0), 
# MAGIC         2
# MAGIC     ) AS conversion_rate,
# MAGIC     
# MAGIC     -- Driver context
# MAGIC     ROUND(AVG(driver_score_at_offer), 2) AS avg_driver_score,
# MAGIC     
# MAGIC     -- Revenue metrics
# MAGIC     SUM(CASE WHEN did_sign_up THEN premium_monthly ELSE 0 END) AS total_premium_converted
# MAGIC     
# MAGIC FROM ${catalog}.${schema}.fact_offers
# MAGIC GROUP BY 
# MAGIC     offer_date,
# MAGIC     offer_trigger,
# MAGIC     trip_phase,
# MAGIC     product_name;
# MAGIC

# COMMAND ----------

# MAGIC %sql
# MAGIC CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.agg_driver_conversions (
# MAGIC     device_id STRING,
# MAGIC     driver_name STRING,
# MAGIC     registration_date DATE,
# MAGIC     conversion_date DATE,
# MAGIC     days_to_convert INT,
# MAGIC     trips_to_convert INT,
# MAGIC     offers_seen_before_conversion INT,
# MAGIC     converting_trigger STRING,
# MAGIC     converting_product STRING,
# MAGIC     trip_phase_at_conversion STRING,
# MAGIC     driving_score_at_conversion FLOAT,
# MAGIC     premium_monthly DECIMAL(10,2),
# MAGIC     discount_earned_pct FLOAT
# MAGIC ) USING DELTA;

# COMMAND ----------

# MAGIC %sql
# MAGIC INSERT INTO ${catalog}.${schema}.agg_driver_conversions
# MAGIC SELECT
# MAGIC     c.device_id,
# MAGIC     d.driver_name,
# MAGIC     d.registration_date,
# MAGIC     c.signup_date AS conversion_date,
# MAGIC     c.days_since_registration AS days_to_convert,
# MAGIC     c.trips_before_signup AS trips_to_convert,
# MAGIC     
# MAGIC     -- Count offers seen before conversion
# MAGIC     (
# MAGIC         SELECT COUNT(*)
# MAGIC         FROM ${catalog}.${schema}.fact_offers o
# MAGIC         WHERE o.device_id = c.device_id
# MAGIC           AND o.offered_at < c.signed_up_at
# MAGIC     ) AS offers_seen_before_conversion,
# MAGIC     
# MAGIC     c.converting_trigger,
# MAGIC     c.product_name AS converting_product,
# MAGIC     c.trip_phase_at_conversion,
# MAGIC     c.driving_score AS driving_score_at_conversion,
# MAGIC     c.premium_monthly,
# MAGIC     c.discount_pct AS discount_earned_pct
# MAGIC     
# MAGIC FROM ${catalog}.${schema}.fact_conversions c
# MAGIC INNER JOIN ${catalog}.${schema}.dim_drivers d
# MAGIC     ON c.device_id = d.device_id;

# COMMAND ----------

# MAGIC %sql
# MAGIC truncate table ${catalog}.${schema}.agg_driver_conversions

# COMMAND ----------

# MAGIC %sql truncate table ${catalog}.${schema}.agg_offer_performance

# COMMAND ----------

# MAGIC %sql
# MAGIC CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.agg_location (
# MAGIC     converting_trigger STRING,
# MAGIC     state STRING,
# MAGIC     trip_cnt INT
# MAGIC ) USING DELTA;

# COMMAND ----------

# MAGIC %sql
# MAGIC insert into ${catalog}.${schema}.agg_location
# MAGIC select converting_trigger, state, trip_count
# MAGIC from (
# MAGIC   select
# MAGIC     converting_trigger,
# MAGIC     state,
# MAGIC     count(trip_id) as trip_count,
# MAGIC     row_number() over (partition by converting_trigger,state order by count(trip_id) desc) as rn
# MAGIC   from (
# MAGIC     select
# MAGIC       trip_id,
# MAGIC       converting_trigger,
# MAGIC       ai_extract(
# MAGIC         ai_query(
# MAGIC           "${llm_endpoint}",
# MAGIC           concat(
# MAGIC             "Given the latitude ", embedded_purchase_latitude, 
# MAGIC             " and longitude ", embedded_purchase_longitude, 
# MAGIC             ", return the state in the format: State."
# MAGIC           )
# MAGIC         ),
# MAGIC         array('state')
# MAGIC       ).state as state
# MAGIC     from ${catalog}.${schema}.trips
# MAGIC     where did_convert = true
# MAGIC       and embedded_purchase_latitude is not null
# MAGIC       and embedded_purchase_longitude is not null
# MAGIC   )
# MAGIC   group by converting_trigger, state
# MAGIC )
# MAGIC where rn = 1

# COMMAND ----------

# MAGIC %sql
# MAGIC truncate table ${catalog}.${schema}.agg_location
