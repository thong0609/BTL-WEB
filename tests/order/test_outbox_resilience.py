"""The outbox loop keeps running through transient database failures."""

import asyncio

import pytest
from sqlalchemy.exc import OperationalError

from commerce_order.messaging.outbox import OutboxPublisher
from commerce_order.settings import Settings


class FlakyRepository:
    """claim() fails twice (as during a database blip), then succeeds with nothing to do."""

    def __init__(self) -> None:
        self.calls = 0
        self.recovered = asyncio.Event()  # created inside the running loop

    async def claim(self, *_args: object) -> list[object]:
        self.calls += 1
        if self.calls <= 2:
            raise OperationalError("select", {}, TimeoutError())
        self.recovered.set()
        return []


class NoBroker:
    async def publish(self, *_args: object) -> None:
        raise AssertionError("nothing to publish")


def test_outbox_run_retries_after_database_errors() -> None:
    asyncio.run(_run_through_blip())


async def _run_through_blip() -> None:
    repository = FlakyRepository()
    settings = Settings(app_env="test", order_worker_poll_seconds=0.05)
    publisher = OutboxPublisher(repository, NoBroker(), settings)  # type: ignore[arg-type]
    task = asyncio.create_task(publisher.run())
    try:
        await asyncio.wait_for(repository.recovered.wait(), timeout=5)
        assert not task.done()
        assert repository.calls == 3
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
