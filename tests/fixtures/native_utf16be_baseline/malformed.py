"""Strict malformed input: retain genuine type, args, message and metadata."""
def evidence(label, form, source, exc):
    print("error", label, form, type(exc).__name__, str(exc))
    print("args", label, form, repr(exc.args))
    if isinstance(exc, UnicodeError):
        try:
            print("fields", label, form, exc.encoding, exc.start, exc.end,
                  exc.reason, repr(exc.object))
            print("identity", label, form, exc.object == source,
                  exc.object is source, exc.args[1] is exc.object)
        except Exception as meta:
            print("fields-error", label, form, type(meta).__name__, str(meta))

def bad_enc(label, text, encoding):
    for form in ["direct", "saved"]:
        try:
            if form == "direct":
                result = text.encode(encoding)
            else:
                method = text.encode
                result = method(encoding)
            print("value", label, form, result.hex())
        except Exception as exc:
            evidence(label, form, text, exc)

def bad_dec(label, payload, encoding):
    for form in ["direct", "saved"]:
        try:
            if form == "direct":
                result = payload.decode(encoding)
            else:
                method = payload.decode
                result = method(encoding)
            print("value", label, form, repr(result))
        except Exception as exc:
            evidence(label, form, payload, exc)

for label, text in [
    ("high", "\ud800"), ("low", "\udc00"),
    ("split", "\ud800\udc00"), ("adjacent", "\ud800\ud801"),
    ("scalar-prefix", "😀\ud800"), ("bmp-prefix", "中\udc00A"),
    ("mixed", "😀\ud800\udc00A"),
]:
    bad_enc(label, text, "utf-16-be")

for label, payload in [
    ("odd", b"\x00"), ("odd-prefix", b"\x00A\xff"),
    ("high-end", b"\xd8\x00"), ("high-odd", b"\xd8\x00\x01"),
    ("low-only", b"\xdc\x00"), ("high-normal", b"\xd8\x00\x00A"),
    ("high-high-low", b"\xd8\x00\xd8\x01\xdc\x00"),
    ("pair-low", b"\xd8\x3d\xde\x00\xdc\x00"),
    ("prefix-high-end", b"\x00A\xd8\x00"),
]:
    bad_dec(label, payload, "utf-16-be")

bad_enc("old-utf8-surrogate", "\ud800\udc00", "utf-8")
bad_enc("old-ascii", "Aé", "ascii")
bad_enc("old-latin1", "A中", "latin-1")
bad_dec("old-utf8-invalid", b"\xff", "utf-8")
bad_dec("old-ascii-invalid", b"\xff", "ascii")
print("finished malformed")
