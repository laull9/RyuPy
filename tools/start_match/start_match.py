"""Same subject and window: match is pinned to pos; search and fullmatch are separate."""
import re


def record(p, s, m):
    if m is None:
        print("no")
    else:
        print(m.re is p, m.string is s, m.pos, m.endpos, m.span(), repr(m.group()), repr(m.groups()), repr(m.groupdict()))


def verify(pattern, s, flags, pos, end):
    p = re.compile(pattern, flags)
    record(p, s, p.match(s, pos, end))
    record(p, s, p.search(s, pos, end))
    record(p, s, p.fullmatch(s, pos, end))
    print([m.span() for m in p.finditer(s, pos, end)])
    record(p, s, p.match(s, pos, end))


for pattern in [r"\Aa", "^a", "(?<=x)a", "(?<!x)a", r"\ba", "a$", r"a\Z", "(a|ab)(b)?", "(?=.)", "a*?", "", "(ab)+", r"(?P<word>a+)(?P=word)", r"(a)\1"]:
    for pos, end in [(1, 2), (1, 7), (0, 8), (-2, 0), (3, 1), (15, 18)]:
        if pos <= end or pattern != "":
            verify(pattern, "xaaabab!", 0, pos, end)
verify("^a", "x\na\nA", re.M, 2, 3)
verify("^a", "x\na\nA", re.M, 1, 5)
verify("[a-z]+", "😀ſİıKa", re.I, 1, 6)
verify("[a-z]+", "😀ſİıKa", re.I | re.A, 1, 6)
verify("a . b  # test", "汉A\nB", re.I | re.S | re.X, 1, 4)
verify("(?<=汉)a", "汉a", re.U, 1, 2)
verify("(?P<item>.)(.)?", "😀甲e\u0301", 0, 0, 2)
for s in ["\ud800Q\udfff", "\0😀x", "😀"]:
    for pos in [0, 1, 2, 3]:
        m = re.compile(".").match(s, pos)
        if m is None:
            print("no")
        else:
            print(m.span(), [ord(c) for c in m.group()])

for pattern in [r"(?i)abc", r"(?im)^ab", r"(?s).+", r"(?a)\w+", r"(?u)\w+", r"(?x) a b", r"(?<=x)(a)(b)?", r"(x)?(?(1)a|b)", r"\Aab|b", r"(?=a)|a", r"(?P<p>a)b(?P=p)", r"(?<!b)\ba", r"a(?=b)", r"a(?!b)", r"(?:a|aa)*b"]:
    for text in ["xaba", "ABc", "\naB\n", "😀abc", "\0abab", "aabbxyz", "------------------------------abc"]:
        for pos, end in [(0, len(text)), (1, len(text)), (2, len(text)), (-3, 2), (1, 1), (2, 4)]:
            verify(pattern, text, 0, pos, end)
for s in [b"_aa\0X", bytearray(b"_aa\0X")]:
    for pattern in [b"^a", b"(?<=_)a", b"a$", b"(?P<one>a)(?P=one)", b"(a|aa)+", b""]:
        for pos, end in [(0, 5), (1, 3), (2, 3), (1, 2)]:
            verify(pattern, s, 0, pos, end)
verify(b"[a-z]+", b"0ABC\xff", re.I, 1, 5)
