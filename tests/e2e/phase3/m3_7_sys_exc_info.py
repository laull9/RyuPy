# 当前异常查询以实际处理链和 traceback 节点为权威（原生版本 CPython 3.12）。
import sys
import types
from sys import exc_info as snapshot

a = snapshot()
print("idle", a == (None, None, None), a is not snapshot(), sys.exc_info is snapshot)
def shadow():
    return "shadow"
sys.exc_info = shadow
print("alias", sys.exc_info(), snapshot() == a)
sys.exc_info = snapshot

class Tagged(ValueError):
    pass

def fail():
    raise Tagged("outer")

def inspect_current(error):
    kind, value, tb = snapshot()
    return kind is type(error), value is error, tb is error.__traceback__, type(tb) is types.TracebackType

def rethrow():
    raise

try:
    fail()
except Tagged as error:
    kind, same, head = snapshot()
    print("user", kind is Tagged, same is error, inspect_current(error), head.tb_next is not None)
    head.tb_next = None
    print("live head", snapshot()[2] is head, snapshot()[2].tb_next is None)
    try:
        raise KeyError("inner")
    except KeyError as nested:
        print("inner", inspect_current(nested), nested.__context__ is error)
    print("restored", inspect_current(error))
    try:
        rethrow()
    except Tagged as caught:
        print("bare", caught is error, inspect_current(caught))
    print("dynamic", inspect_current(error))
print("outside", snapshot() == a)

def pending():
    try:
        raise RuntimeError("pending")
    finally:
        kind, error, tb = snapshot()
        print("pending", kind is RuntimeError, tb is error.__traceback__, tb is not None)
try:
    pending()
except RuntimeError as caught:
    print("caught", inspect_current(caught))

def sequence():
    try:
        raise ValueError("owned")
    except ValueError as owned:
        yield inspect_current(owned)
        yield inspect_current(owned)
    yield snapshot() == a

it = sequence()
try:
    raise KeyError("caller")
except KeyError as caller:
    print("first", next(it))
    print("caller", inspect_current(caller))
print("second", next(it))
print("third", next(it))
print("done", snapshot() == a)
