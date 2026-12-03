# Gate 0 preflight: Ray on Databricks classic compute (ML runtime).
# Pass: a Ray cluster starts on the Spark cluster and a remote task returns.
import json
import os

import ray
from ray.util.spark import setup_ray_cluster, shutdown_ray_cluster

setup_ray_cluster(max_worker_nodes=1, num_cpus_worker_node=2, num_gpus_worker_node=0)
ray.init(ignore_reinit_error=True)


@ray.remote
def square(x):
    return x * x


out = ray.get([square.remote(i) for i in range(8)])
result = {"dbr": os.environ.get("DATABRICKS_RUNTIME_VERSION"), "ray_version": ray.__version__, "results": out, "pass": out == [i * i for i in range(8)]}
shutdown_ray_cluster()
print("PREFLIGHT_RAY " + json.dumps(result))
if not result["pass"]:
    raise SystemExit("Ray preflight failed: " + json.dumps(result))
