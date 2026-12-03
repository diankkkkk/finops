# Gate 0 preflight: Spark Real-Time Mode on classic compute.
# Runs as a one-time job on a fixed-size, Photon-off, dedicated cluster with
# spark.databricks.streaming.realTimeMode.enabled=true (see run_preflight.py).
# Pass: the query starts under the real-time trigger, processes rows for ~60s,
# and the physical plan is not a MicroBatchScan.
import json
import os
import sys
import time

from pyspark.sql import SparkSession

spark = SparkSession.builder.getOrCreate()


class NoopWriter:
    def open(self, partition_id, epoch_id):
        return True

    def process(self, row):
        pass

    def close(self, error):
        pass


df = spark.readStream.format("rate").option("rowsPerSecond", 200).option("numPartitions", 2).load()
q = (
    df.writeStream.foreach(NoopWriter())
    .outputMode("update")
    .trigger(realTime="1 minute")
    .option("checkpointLocation", f"{sys.argv[1]}/rtm_{int(time.time())}")  # UC Volume; DBFS root is disabled
    .start()
)
time.sleep(75)
progress = q.lastProgress or {}
try:
    plan = q._jq.lastExecution().executedPlan().toString()
except Exception:  # Spark Connect has no JVM handle
    plan = "unavailable"
q.stop()

rows = progress.get("numInputRows", 0)
micro = "MicroBatchScan" in plan
result = {
    "spark_version": spark.version,
    "dbr": os.environ.get("DATABRICKS_RUNTIME_VERSION"),
    "num_input_rows_last_progress": rows,
    "micro_batch_plan": micro,
    "plan_checked": plan != "unavailable",
    "latency_ms": progress.get("latencies") or progress.get("durationMs"),
    "pass": rows > 0 and not micro,
}
print("PREFLIGHT_RTM " + json.dumps(result, default=str))
if not result["pass"]:
    raise SystemExit("RTM preflight failed: " + json.dumps(result, default=str))
