import asyncio
import anyio
import inspect

async def probe(limit):
    f = anyio.SpooledTemporaryFile(max_size=limit)
    try:
        await f.write(b"abcdef")
        await f.seek(0)
        data = await f.read(2)
        more = await f.read1(2)
        print(f._rolled, data, more, f.closed)
    finally:
        await f.aclose()
    print(f.closed)

async def main():
    for method in ("aclose","read","read1"):
        code = getattr(anyio.SpooledTemporaryFile, method)
        assert inspect.getclosurevars(code).nonlocals["__class__"] is anyio.SpooledTemporaryFile
    await probe(100)
    await probe(1)

asyncio.run(main())
