import re
def check(p, text, late, end, word):
    for i in range(11):
        m = p.match(late, 0)
        m2 = p.search(late, 0)
        m3 = p.match(text, 1, end)
        print(m is None, m2.span(), m3.span(), repr(m3.groups()), m3.string is text)
    print([m.span() for m in p.finditer(text, 0, end)])
    print(p.fullmatch(text, 1, end).span(), repr(p.sub(word, text)))
check(re.compile("(?<=x)(?P<a>a+)(?P=a)"), "xaaaa!", "-" * 8192 + "xaa", 5, "T")
check(re.compile("(?m)^(a+)$"), "\naaa!", "-" * 8192 + "\naaaa", 4, "Y")
check(re.compile("(?<=😀)(.)"), "😀龙!", "-" * 8192 + "😀龙", 2, "U")
check(re.compile(b"(?<=x)(a+)"), b"xaa!", b"-" * 8192 + b"xa", 3, b"V")
p = re.compile(b"(?<=x)(a+)")
buf=bytearray(b"-" * 8192 + b"xaa")
for i in range(11):
    print(p.match(buf, 0) is None, p.search(buf).span(), p.match(buf, 8193).span(), p.findall(buf))
