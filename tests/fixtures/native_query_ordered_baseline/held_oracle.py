import urllib.parse as u
def emit(label, f):
    try:
        print(label, "ok", repr(f()))
    except Exception as e:
        print(label, "error", type(e).__name__, str(e))
emit("bytes", lambda: u.parse_qsl(b"a=1&b=%FF"))
emit("byte_sep", lambda: u.parse_qsl("a=1;b=2", separator=b";"))
emit("bytearray", lambda: u.parse_qsl(bytearray(b"a=1")))
emit("strict_invalid", lambda: u.parse_qsl("a=%FF", errors="strict"))
emit("unknown_encoding", lambda: u.parse_qsl("a=%41", encoding="unknown-xyz"))
class S(str): pass
emit("subclass", lambda: u.parse_qsl(S("a=1")))
class Max:
    def __lt__(self, other):
        print("compare", other)
        return False
emit("custom_max", lambda: u.parse_qsl("a=1&b=2", max_num_fields=Max()))
