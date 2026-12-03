import asyncio

import pytest

from src.common.aio import run_sync


async def _value():
    return 42


async def _boom():
    raise ValueError("boom")


def test_returns_the_coroutine_value():
    assert run_sync(_value()) == 42


def test_works_inside_a_running_loop():
    # A Databricks job task already runs an event loop; plain asyncio.run raises here.
    async def in_loop():
        return run_sync(_value())

    assert asyncio.run(in_loop()) == 42


def test_reraises_the_coroutine_exception():
    with pytest.raises(ValueError, match="boom"):
        run_sync(_boom())
