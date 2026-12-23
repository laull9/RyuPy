import keeper

try:
    import subject
except ValueError as caught:
    print("retry", caught is keeper.failure)
    assert caught is keeper.failure and keeper.fail

import subject
print("definitions", keeper.definitions)
assert len(keeper.handles) == (2 if keeper.fail else 1)
current, change, live = keeper.handles[-1]
assert current is subject.start
assert current.__globals__ is subject.__dict__
change(211)
old, oldchange, oldlog = keeper.handles[0]
if keeper.fail:
    assert old is not current and old.__globals__ is not current.__globals__
    oldchange(111)

ticket = ["first"]
left = old(ticket)
right = current(["second"])
ticket[0] = "live reference"
ticket = ["caller rebound"]
current.__defaults__ = (909,)
cancel = current(["cancel"])
unopened = current(["unopened"])
unopened.close()
assert not oldlog and not live
print("lazy", oldlog, live, left is not right)
if keeper.fail:
    oldchange(112)
change(212)
print("started", left.send(None), right.send(None), cancel.send(None))
if keeper.fail:
    oldchange(113)
change(213)
print("live", oldlog, live)
marker = ValueError("cancelled")
try:
    cancel.throw(marker)
except ValueError as caught:
    print("thrown", caught is marker)
    assert caught is marker
else:
    raise AssertionError("throw returned")
right.close()
right.close()
try:
    left.send("sent")
except StopIteration as stop:
    print("return", stop.value)
else:
    raise AssertionError("no completion")
print("events", oldlog, live)
print("independent", oldlog is not live, current.__globals__ is subject.__dict__)
