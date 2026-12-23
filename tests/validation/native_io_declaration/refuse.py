"""明确拒绝未认证的实例与descriptor；类定义的已执行前缀不能被吞掉。"""
import io
events = []
class Original(io.TextIOWrapper):
    def __init__(self, raw):
        events.append("init")
    def __del__(self):
        events.append("automatic destructor")
class Allocate(Original):
    def __new__(cls, raw):
        events.append("new")
        return object.__new__(cls)

raw = io.BytesIO(b"data")
def attempt(label, operation):
    try:
        operation()
    except NotImplementedError:
        print(label, "refused", raw.closed, raw.getvalue())
    else:
        print(label, "unexpected success")
attempt("constructor", lambda: Original(raw))
attempt("custom allocator", lambda: Allocate(raw))
attempt("root allocator", lambda: object.__new__(Original))
attempt("native descriptor", lambda: Original.write(raw, "impossible"))
attempt("root descriptor", lambda: io.TextIOWrapper.__init__(raw, raw))
print("instance callbacks", events)
class Recorder:
    def __set_name__(self, owner, key):
        events.append(key)
Old = Original
try:
    class Old(io.TextIOWrapper):
        events.append("body")
        watcher = Recorder()
except NotImplementedError:
    print("descriptor refused", Old is Original, events)
else:
    print("descriptor unexpectedly succeeded")
print("storage still usable", raw.read())
