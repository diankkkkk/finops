import json

import ray
from serverless_gpu import ray_init


ray_init()


@ray.remote(num_gpus=1)
def cluster_probe():
    return {
        "gpu_ids": ray.get_gpu_ids(),
        "resources": ray.cluster_resources(),
    }


result = {
    "cluster_resources": ray.cluster_resources(),
    "probe": ray.get(cluster_probe.remote()),
}
print("AIR_RUNTIME_RAY " + json.dumps(result, sort_keys=True))
ray.shutdown()
