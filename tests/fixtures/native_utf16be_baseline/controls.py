"""Old binding and immutable/mutable/file-domain boundaries."""
import sys

def observe(label, call):
    try:
        value = call()
        print("control-value", label, repr(value))
    except Exception as exc:
        print("control-error", label, type(exc).__name__, str(exc))

data = b"\x00A"
text = "A"
saved_enc = text.encode
saved_dec = data.decode
observe("encode-explicit-strict", lambda: text.encode("utf-16-be", "strict"))
observe("encode-saved-explicit-strict", lambda: saved_enc("utf-16-be", "strict"))
observe("encode-keyword", lambda: text.encode(encoding="utf-16-be", errors="strict"))
observe("encode-root", lambda: str.encode(text, "utf-16-be"))
observe("decode-explicit-strict", lambda: data.decode("utf-16-be", "strict"))
observe("decode-saved-explicit-strict", lambda: saved_dec("utf-16-be", "strict"))
observe("decode-keyword", lambda: data.decode(encoding="utf-16-be"))
observe("decode-saved-keyword", lambda: saved_dec(encoding="utf-16-be"))
observe("decode-errors-only", lambda: data.decode(errors="strict"))
observe("decode-root", lambda: bytes.decode(data, "utf-16-be"))
observe("decode-mutable", lambda: bytearray(data).decode("utf-16-be"))
observe("decode-mutable-old", lambda: bytearray(b"A").decode("utf-8"))

def raw_file(path):
    with open(path, "rb") as fp:
        return fp.read()

def text_file(path):
    with open(path, "r", encoding="utf-16-be") as fp:
        return fp.read()

observe("raw-file", lambda: raw_file(sys.argv[1]))
observe("text-file-be", lambda: text_file(sys.argv[1]))
print("finished controls")
