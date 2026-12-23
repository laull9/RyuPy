# 文本载体与原对象身份分离；不调用用户的 __str__，也不从代理伪造文本。
import re

events = []

class Text(str):
    def __str__(self):
        events.append("coercion")
        return "wrong"

class Child(Text):
    pass

class Proxy:
    def __str__(self):
        events.append("proxy")
        return "wrong"

s = Child("A😀:12:34")
p = re.compile(r":(\d+)")
print(p.findall(s), re.split(p, s), p.split(s, -1)[0] is s)
for m in (p.search(s, 1, 6), p.match(s, 2), p.fullmatch(s, 2, 5), re.search(p, s)):
    print(m.string is s, m.re is p, m.span(), m.pos, m.endpos, type(m.group(1)) is str)
print([(m.string is s, m.span()) for m in re.finditer(r"(?=:)", s)])

def replace(m):
    print(m.string is s, type(m.group()) is str, m.span(1))
    return m.group(1)

print(re.subn(p, replace, s))
print(p.sub(r"[\1]", s, 1))
t = Text("a&amp;b")
result = re.compile(r"&(?!amp;)").sub("&amp;", t)
print(result, result is t, type(result) is str, type(re.split("z", t)[0]) is str)
print([m.span() for m in re.finditer(".", Text("😀\0x"))])
for wrong in (Proxy(), b"x", None, 42):
    try:
        re.sub("x", "y", wrong)
    except TypeError:
        print("reject")
    else:
        raise AssertionError("invalid subject")
try:
    re.search(b"x", s)
except TypeError:
    print("domain")
else:
    raise AssertionError("invalid domain")
print(events)
