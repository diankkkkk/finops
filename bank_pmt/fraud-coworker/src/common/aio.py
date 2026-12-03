"""Run a coroutine from sync code, also inside a Databricks job task (which already runs an event loop)."""
import asyncio
import concurrent.futures


def run_sync(coro):
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, coro).result()
