import asyncio, anyio, inspect, hashlib
from pathlib import Path
assert hashlib.sha256(Path(inspect.getfile(anyio.Condition.wait_for)).read_bytes()).hexdigest()=='814b478ed64c7ff4c13f23767e5f3b3977e676b31f6b1f0ae31ab36b06c9fb4e'
async def trial(cls):
    cond = cls()
    calls = []
    class Result:
        def __init__(self, b): self.b = b
        def __bool__(self):
            calls.append(('bool', self.b))
            return self.b
    yes=Result(True)
    def predicate():
        calls.append("predicate")
        if len(calls)==1: return Result(False)
        return yes
    async def notify():
        async with cond:
            calls.append("notify")
            cond.notify()
    async with cond:
        notifier = asyncio.create_task(notify())
        result = await cond.wait_for(predicate)
        assert result is yes
        print(calls)
        error = LookupError("sentinel")
        def fail():
            raise error
        try: await cond.wait_for(fail)
        except LookupError as e: print(e is error,cond.locked())
        else: assert False
    await notifier
async def main():
    await trial(anyio.Condition)
    await trial(asyncio.Condition)
asyncio.run(main())
