# 第一行和后续行、非空空白行、CR/LF、全体 Python 空白与邻近反例。
import inspect


def emit(text):
    print(len(text), [ord(c) for c in text])


for sample in ("", " \t\n  \n   ", " \t X  \n\tfirst\n\t  later \n\t\n",
               "  A\r\n   B\r\n\t  C\r\n", "\n\t🦆\tZ\n\t字\tW", "  foo\n \n    bar\n  ",
               "\n  \ud801\udc00\tx\n   \ud800", "Show this message and exit."):
    emit(inspect.cleandoc(doc=sample))
for point in (9, 10, 11, 12, 13, 28, 29, 30, 31, 32, 133, 160, 5760,
              8192, 8193, 8194, 8195, 8196, 8197, 8198, 8199, 8200, 8201, 8202,
              8232, 8233, 8239, 8287, 12288, 0, 27, 33, 6158, 8203, 65279):
    ch = chr(point)
    emit(inspect.cleandoc(ch + "x\n" + ch + "y\n   z"))
