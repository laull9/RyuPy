"""码点坐标实验：以本轮 CPython 为预言，覆盖代理、边界、区域和可回溯的捕获。"""
import re


def verify(text):
    print(len(text), [ord(c) for c in text], [ord(c) for c in text[::-1]])
    for index in [-100, -1, 0, 1, 2, 100]:
        try:
            print(index, ord(text[index]))
        except IndexError:
            print("out")
    print([ord(c) for c in text[1:-1]])
    print([ord(c) for c in text[::2]])


for text in ["", "汉\0e\u0301", "😀a\0😀", "\ud800A\udfff", "\0\ud83d\ude00😀\0"]:
    verify(text)

for text in ["汉", "😀", "\0", "e\u0301"]:
    subject = text + "aab" + text
    for pos in [-4, 0, 1, 2]:
        found = re.compile("(a|aa)(b)").search(subject, pos, len(subject) - 1)
        if found is not None:
            print(found.pos, found.endpos, found.span(), found.span(1), found.groups())
    print(re.compile(".*?").findall(subject, 0, len(subject) - 1))
    print(re.compile("(a+)").sub(r"<\1>", subject))
    print(re.compile("(a+)").split(subject))
    print(re.compile("(?=a)").sub("-", subject))
    print(re.compile("[a-z]+", re.I).findall(text + "ſK"))
