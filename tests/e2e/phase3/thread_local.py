# Same unmodified public operations as a nested current-context stack.
import threading
from _thread import _local
from threading import local

state = local()
other = local()
print(local is threading.local, local is _local, type(state) is local, isinstance(state, local))
print(local.__module__, local.__name__, local.__base__ is object, state.__class__ is local)
mapping = state.__dict__
print(mapping is state.__dict__, mapping is not other.__dict__)

def peek(silent=False):
    try:
        return state.stack[-1]
    except (AttributeError, IndexError) as exc:
        if not silent:
            raise RuntimeError("no context") from exc

def push(ctx):
    state.__dict__.setdefault("stack", []).append(ctx)

def pop():
    state.stack.pop()

def empty():
    print(peek(True))
    try:
        peek()
    except RuntimeError as exc:
        print(type(exc.__cause__).__name__, str(exc))
    try:
        pop()
    except (AttributeError, IndexError) as exc:
        print(type(exc).__name__, str(exc))

empty()
push("parse")
pop()
push("outer")
push("inner")
print(peek(), peek(), len(mapping["stack"]))
pop()
print(peek(), mapping["stack"] is state.stack)
pop()
empty()
mapping["x"] = 3
state.x += 1
print(mapping["x"], hasattr(other, "x"))
del state.x
print("x" in mapping)
mapping["__dict__"] = 10
mapping["__class__"] = "shadow"
print(state.__dict__ is mapping, state.__class__, type(state) is local, isinstance(state, local))
del mapping["__class__"]
print(state.__class__ is local)
state.__bool__ = lambda: False
print(bool(state), state.__bool__())

for i in range(10):
    try:
        if i == 0:
            local(1)
        elif i == 1:
            local(key=1)
        elif i == 2:
            state.__dict__ = {}
        elif i == 3:
            del state.__dict__
        elif i == 4:
            del state.x
        elif i == 5:
            state.__class__ = int
        elif i == 6:
            del state.__class__
        elif i == 7:
            object.__setattr__(state, "other", 1)
        elif i == 8:
            object.__delattr__(state, "stack")
        else:
            state.__class__ = "x"
    except (TypeError, AttributeError) as exc:
        print(i, type(exc).__name__, str(exc))
print(state.__dict__ is mapping, state.stack, hasattr(state, "other"))
state.nullable = None
print(state.nullable is None, "nullable" in mapping)
for name in ("", "中\x00a", "中\x00b", "\x00", "𝕊", "__dict__\x00"):
    setattr(state, name, None)
    print(name in mapping, getattr(state, name) is None)
    delattr(state, name)
    print(name not in mapping)
