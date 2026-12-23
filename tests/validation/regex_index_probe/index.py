import re

pair = chr(0xd800) + chr(0xdc00)
scalar = chr(0x10000)
empty = re.compile("")
for label, s in [("pair", pair), ("scalar", scalar)]:
    try:
        m = empty.search(s)
        print("subject", label, len(s), m.endpos, m.span(), m.string is s)
        print("spans", label, [v.span() for v in empty.finditer(s)])
    except Exception as e:
        print("subject-error", label, type(e).__name__)
    try:
        print("module-split", label, [[ord(ch) for ch in part] for part in re.split("", s)])
        print("bound-split", label, [[ord(ch) for ch in part] for part in empty.split(s)])
    except Exception as e:
        print("split-error", label, type(e).__name__)

for label, first, second in [("pair-first", pair, scalar), ("scalar-first", scalar, pair)]:
    try:
        re.purge()
        a = re.compile(first)
        b = re.compile(second)
        print("cache", label, a is b, a.pattern is first, b.pattern is second,
              bool(a.fullmatch(first)), bool(a.fullmatch(second)), bool(b.fullmatch(first)), bool(b.fullmatch(second)))
    except Exception as e:
        print("cache-error", label, type(e).__name__)
