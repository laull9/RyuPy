# Fixed UCD category baseline, no generated table or native exhaustive missing call.
import unicodedata

print("ucd", unicodedata.unidata_version)
points = (
    ("Cn", 0x0378), ("Lu", 0x0041), ("Ll", 0x0061), ("Lt", 0x01C5),
    ("Lm", 0x02B0), ("Lo", 0x4E00), ("Mn", 0x0301), ("Mc", 0x0903),
    ("Me", 0x0488), ("Nd", 0x0030), ("Nl", 0x2160), ("No", 0x00B2),
    ("Pc", 0x005F), ("Pd", 0x002D), ("Ps", 0x0028), ("Pe", 0x0029),
    ("Pi", 0x2018), ("Pf", 0x2019), ("Po", 0x0021), ("Sm", 0x002B),
    ("Sc", 0x0024), ("Sk", 0x005E), ("So", 0x2603), ("Zs", 0x0020),
    ("Zl", 0x2028), ("Zp", 0x2029), ("Cc", 0x0000), ("Cf", 0x200D),
    ("Cs", 0xD800), ("Co", 0xE000), ("low-surrogate", 0xDFFF),
    ("noncharacter", 0xFDD0), ("max-codepoint", 0x10FFFF),
    ("astral-private", 0x100000), ("astral-symbol", 0x1F600),
    ("astral-combining", 0x1D165), ("new14", 0x1FAE0),
    ("new15-kawi", 0x11F02), ("new15-nag", 0x1E4D0),
)
for label, number in points:
    char = chr(number)
    print("old", label, number, unicodedata.east_asian_width(char), unicodedata.combining(char))
    try:
        result = unicodedata.category(char)
        print("category", label, number, result)
    except AttributeError as e:
        print("missing-category", label, type(e).__name__, str(e))

for name in ("east_asian_width", "combining", "category"):
    try:
        method = getattr(unicodedata, name)
    except AttributeError as e:
        print("guard-missing", name, type(e).__name__, str(e))
        continue
    for label, value in (("empty", ""), ("multi", "ab"), ("combining-sequence", "e\u0301"), ("bytes", b"A"), ("int", 65), ("none", None)):
        try:
            print("guard-result", name, label, method(value))
        except TypeError as e:
            print("guard-error", name, label, type(e).__name__, str(e))
    try:
        print("guard-result", name, "noarg", method())
    except TypeError as e:
        print("guard-error", name, "noarg", type(e).__name__, str(e))
    try:
        print("guard-result", name, "two", method("a","b"))
    except TypeError as e:
        print("guard-error", name, "two", type(e).__name__, str(e))
    try:
        print("guard-result", name, "keyword", method(chr="a"))
    except TypeError as e:
        print("guard-error", name, "keyword", type(e).__name__, str(e))
