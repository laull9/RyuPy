import anyio
import asyncio

async def trial(single):
    seen = []
    ready = asyncio.Event()
    release = asyncio.Event()
    tasks = []

    async def cleanup():
        await release.wait()
        seen.append("clean")

    async def work():
        ready.set()
        if single:
            asyncio.current_task().cancel("once")
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError as first:
            seen.append(first)
            task = asyncio.create_task(cleanup())
            tasks.append(task)
            if single:
                release.set()
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError as second:
                assert second is not first and second.__context__ is first
                assert second.__cause__ is None and second.args == first.args
                seen.append(second)
                raise
            raise

    async def watcher():
        await ready.wait()
        return 19

    async with anyio.as_completed(work(), watcher()) as stream:
        handle = await stream.receive()
        assert handle.return_value == 19
        if single:
            cancelled = await stream.receive()
            assert cancelled.status.name == "CANCELLED"
    stats = stream.statistics()
    assert stats.open_receive_streams == 0 and stats.open_send_streams == 0
    assert len(tasks) == 1 and tasks[0].done() == single
    if single:
        assert seen[1] == "clean" and len(seen) == 2
    else:
        assert len(seen) == 2 and seen[1].__context__ is seen[0]
        release.set()
        await tasks[0]
        assert seen[2] == "clean"
    print(single, handle.return_value, len(seen), seen[-1])

async def main():
    await trial(True)
    await trial(False)

asyncio.run(main())
