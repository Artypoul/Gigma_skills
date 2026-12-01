"""Exercise the authored bounded-pipeline recipe, including child cancellation."""

import asyncio
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = (
    ROOT
    / "plugins/fastapi-deep-implementation/skills/fastapi-deep-implementation"
    / "references/async-and-capacity.md"
)
# This is a hang guard, not a latency or performance assertion.
GUARD_TIMEOUT = 2.0


def load_authored_example():
    fences = re.findall(r"```python\n(.*?)\n```", REFERENCE.read_text(encoding="utf-8"), re.S)
    matching = [code for code in fences if "async def consume_bounded(" in code]
    if len(matching) != 1:
        raise AssertionError("Expected exactly one authored consume_bounded Python fence")
    namespace = {}
    exec(compile(matching[0], str(REFERENCE), "exec"), namespace)
    return namespace["consume_bounded"]


async def finite_source(size):
    for index in range(size):
        yield str(index)


async def await_cancelled_future():
    future = asyncio.get_running_loop().create_future()
    future.cancel()
    await future


class FastAPIBoundedPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.run_pipeline = load_authored_example()
        self.baseline_tasks = asyncio.all_tasks() - {asyncio.current_task()}

    async def asyncTearDown(self):
        leaked = (
            asyncio.all_tasks()
            - self.baseline_tasks
            - {asyncio.current_task()}
        )
        # Clean up before reporting failure so a broken recipe cannot poison the suite.
        for task in leaked:
            task.cancel()
        if leaked:
            await asyncio.wait_for(
                asyncio.gather(*leaked, return_exceptions=True), GUARD_TIMEOUT
            )
        self.assertFalse(leaked, f"Pipeline leaked {len(leaked)} unfinished task(s)")

    async def test_normal_completion_preserves_items_and_worker_bound(self):
        active = 0
        peak = 0
        seen = []
        all_workers_started = asyncio.Event()

        async def handle(item):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            if active == 3:
                all_workers_started.set()
            try:
                await all_workers_started.wait()
                seen.append(item)
            finally:
                active -= 1

        await asyncio.wait_for(
            self.run_pipeline(finite_source(100), handle, workers=3, pending=5),
            GUARD_TIMEOUT,
        )
        self.assertEqual(sorted(seen, key=int), [str(index) for index in range(100)])
        self.assertEqual(peak, 3)
        self.assertEqual(active, 0)

    async def test_worker_error_propagates_and_cancels_blocked_producer(self):
        async def handle(_item):
            raise ValueError("injected worker failure")

        with self.assertRaises(ExceptionGroup) as caught:
            await asyncio.wait_for(
                self.run_pipeline(finite_source(4), handle, workers=1, pending=1),
                GUARD_TIMEOUT,
            )
        self.assertTrue(any(isinstance(error, ValueError) for error in caught.exception.exceptions))

    async def test_external_cancellation_remains_cancelled_error(self):
        entered = asyncio.Event()
        never = asyncio.Event()

        async def handle(_item):
            entered.set()
            await never.wait()

        task = asyncio.create_task(
            self.run_pipeline(finite_source(4), handle, workers=1, pending=1)
        )
        await asyncio.wait_for(entered.wait(), GUARD_TIMEOUT)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, GUARD_TIMEOUT)

    async def test_independent_worker_cancellation_does_not_strand_producer(self):
        async def handle(_item):
            await await_cancelled_future()

        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(
                self.run_pipeline(finite_source(4), handle, workers=1, pending=1),
                GUARD_TIMEOUT,
            )

    async def test_independent_producer_cancellation_does_not_strand_workers(self):
        never = asyncio.Event()

        async def source():
            yield "first"
            await await_cancelled_future()

        async def handle(_item):
            await never.wait()

        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(
                self.run_pipeline(source(), handle, workers=1, pending=1),
                GUARD_TIMEOUT,
            )


if __name__ == "__main__":
    unittest.main()
