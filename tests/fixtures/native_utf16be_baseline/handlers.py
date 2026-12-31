"""CP-only error-handler oracle: no native handler expansion claim."""
for errors in ["strict", "ignore", "replace", "xmlcharrefreplace", "backslashreplace",
               "surrogatepass", "surrogateescape", "unknown-handler"]:
    for label, text in [("valid", "A"), ("malformed", "\ud800\udc00")]:
        try:
            value = text.encode("utf-16-be", errors)
            print("cp-encode", label, errors, value.hex())
        except Exception as exc:
            print("cp-encode-error", label, errors, type(exc).__name__, str(exc))
    for label, data in [("valid", b"\x00A"), ("odd", b"\xff"), ("high", b"\xd8\x00")]:
        try:
            value = data.decode("utf-16-be", errors)
            print("cp-decode", label, errors, repr(value), [ord(c) for c in value])
        except Exception as exc:
            print("cp-decode-error", label, errors, type(exc).__name__, str(exc))
print("finished handlers")
