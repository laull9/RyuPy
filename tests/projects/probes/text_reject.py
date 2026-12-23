"""仅 B：拒绝发生在任何 Python 写入、回调或底流所有权转移之前。"""
import io
import sys


class Journal(io.TextIOWrapper):
    pass


class Report(Journal):
    def __new__(cls, *args):
        print("unexpected new")
        return object.__new__(cls)

    def __del__(self):
        print("unexpected del")
        self.detach()


raw = io.BytesIO()
try:
    stream = Journal(raw, encoding="utf-8", errors="strict", newline="")
except NotImplementedError:
    print("constructor", raw.closed, raw.getvalue())
else:
    stream.write("tail")
    del stream
    raise RuntimeError("accepted implicit close")
try:
    Report(raw)
except NotImplementedError:
    print("new")
try:
    object.__new__(Journal)
except NotImplementedError:
    print("allocate")
try:
    Report.write(sys.stdout, "unexpected write")
except NotImplementedError:
    print("borrow")
try:
    io.TextIOWrapper.__init__(sys.stdout, raw)
except NotImplementedError:
    print("init")
