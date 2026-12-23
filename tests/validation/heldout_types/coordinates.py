# 不打印代理字符，只检查 Python 码点位置、捕获、替换、匹配及边界。
import re
pat = re.compile("(\u732b)(X?)")
for prefix in ["", "汉\0e\u0301", "漢\0e\u0301"*2048, "\U0001F642", "\ud800A", "A\udfff", "A\U0001f602B"]:
    subject = prefix + "猫X"
    m = pat.search(subject, -2000000000, 2000000000)
    assert m is not None and m.group(1) == "猫" and m.group(2) == "X"
    print(len(subject), m.pos, m.endpos, m.span(), m.span(1), m.span(2))
    print(pat.match(subject, len(prefix)).span(), pat.fullmatch(subject, len(prefix), len(subject)).span())
    print(pat.sub(r"\2\1", subject) == prefix + "X猫", pat.search(subject, 2000000000) is None)
    print([x.span() for x in re.compile("(?=猫)").finditer(subject)])
