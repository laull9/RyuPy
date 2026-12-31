import urllib.parse as u
def emit(label, action):
    try:
        result=action()
        print(label, "ok", repr(result))
    except Exception as e:
        print(label, "error", type(e).__name__, str(e))
emit("bytes", lambda: u.urlunsplit((b"http", b"host", b"a", b"x=1", b"f")))
emit("mixed", lambda: u.urlunsplit(("http", b"host", "a", "", "")))
emit("mixed_empty", lambda: u.urlunsplit(("http", b"", "/a", "", "")))
emit("surrogate", lambda: u.urlunsplit(("", "", "\ud800", "", "")))
class S(str): pass
emit("subclass", lambda: u.urlunsplit(("", "", S("path"), "", "")))
class Sequence:
    def __iter__(self):
        print("iter")
        return iter(["http", "host", "a", "", ""])
emit("custom_iter", lambda: u.urlunsplit(Sequence()))
u.uses_netloc.append("x-test")
try:
    emit("mutable_scheme", lambda: u.urlunsplit(("x-test", "", "/a", "", "")))
finally:
    u.uses_netloc.remove("x-test")
