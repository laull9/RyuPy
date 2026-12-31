"""Exact immutable text and bytes, default strict encoding."""
def points(text):
    return [ord(c) for c in text]

def enc(label, text, encoding, form):
    try:
        if form == "direct":
            value = text.encode(encoding)
        else:
            method = text.encode
            value = method(encoding)
        print("enc", label, encoding, form, value.hex(), len(value))
    except Exception as exc:
        print("enc-error", label, encoding, form, type(exc).__name__, str(exc))

def dec(label, data, encoding, form):
    try:
        if form == "direct":
            value = data.decode(encoding)
        else:
            method = data.decode
            value = method(encoding)
        print("dec", label, encoding, form, points(value), len(value))
    except Exception as exc:
        print("dec-error", label, encoding, form, type(exc).__name__, str(exc))

values = [
    ("empty", "", b""),
    ("ascii", "AZ", b"\x00A\x00Z"),
    ("nul", "A\x00B", b"\x00A\x00\x00\x00B"),
    ("bmp", "é中", b"\x00\xe9\x4e\x2d"),
    ("noncharacters", "\ufffe\uffff", b"\xff\xfe\xff\xff"),
    ("bom", "\ufeffA", b"\xfe\xff\x00A"),
    ("reverse-bom", "\ufffeA", b"\xff\xfe\x00A"),
    ("astral", "😀𐐀", b"\xd8\x3d\xde\x00\xd8\x01\xdc\x00"),
    ("max-scalar", "\U0010ffff", b"\xdb\xff\xdf\xff"),
    ("mixed", "A中😀\x00", b"\x00A\x4e\x2d\xd8\x3d\xde\x00\x00\x00"),
]
for label, text, data in values:
    for form in ["direct", "saved"]:
        enc(label, text, "utf-16-be", form)
        dec(label, data, "utf-16-be", form)
    try:
        print("roundtrip", label, text.encode("utf-16-be") == data,
              data.decode("utf-16-be") == text)
    except Exception as exc:
        print("roundtrip-error", label, type(exc).__name__, str(exc))

for alias in ["utf-16-be", "UTF-16-BE", "utf_16_be", "utf 16 be", "utf-16be",
              "utf_16be", "unicodebigunmarked", "UNICODEBIGUNMARKED",
              "utf  16--be", "utf16be", "utf_16b_e", "utf-16-be-x"]:
    for form in ["direct", "saved"]:
        enc("alias", "A😀", alias, form)
        dec("alias", b"\x00A\xd8\x3d\xde\x00", alias, form)

for label, text, data, encoding in [
    ("utf8", "A中😀", b"A\xe4\xb8\xad\xf0\x9f\x98\x80", "utf-8"),
    ("ascii", "A\x00Z", b"A\x00Z", "ascii"),
    ("latin1", "é\xff", b"\xe9\xff", "latin-1"),
]:
    for form in ["direct", "saved"]:
        enc(label, text, encoding, form)
        dec(label, data, encoding, form)
print("finished valid")
