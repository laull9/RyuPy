# 将相同业务输入交给完整原 CP tokenize.detect_encoding 和原字节切片。
from io import BytesIO
cases = (
    b"# coding: UTF-8\nprint(1)\n",
    b"# coding: latin-1\nx=1\n",
    b"# coding: ascii\nx=1\n",
    b"# comment\n# coding: iso8859.1\n",
    b"# coding: no_such_ryupy_codec\n",
    b"\xef\xbb\xbf# coding: utf-8\n",
    b"\xef\xbb\xbf# coding: latin-1\n",
    b"print(1)\n",
)
for data in cases:
    try:
        encoding, lines = detect_encoding(BytesIO(data).readline)
    except SyntaxError as error:
        print(type(error).__name__, str(error))
    else:
        print(encoding, lines)
