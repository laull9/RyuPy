"""两个独立构造器：真正的分配前后身份、绑定与重复初始化、坏参数的错误次序。"""
from io import BytesIO, TextIOWrapper as Writer

events = []
class PacketLog(Writer):
    def __init__(self, channel, *, tag, **options):
        self.tag = tag
        events.append(self)
        print("bare", self.buffer is None, self.encoding is None, self.line_buffering)
        try: self.flush()
        except ValueError as e: print(str(e))
        super().__init__(channel, encoding="utf-8", **options)
        self.write(tag)

class DecodePort(Writer):
    def __init__(self, label, source):
        self.label = label
        Writer.__init__(self, source, "utf-8", newline="")
        events.append(self)

raw = BytesIO()
a = PacketLog(raw, tag="甲", line_buffering=True)
b = DecodePort("rx", BytesIO("β\r\n".encode()))
print(a is events[0], b is events[1], type(a) is PacketLog, type(b) is DecodePort)
print(a.tag, b.label, a.buffer is raw, a.write.__self__ is a, b.read(), b.newlines == "\r\n")
print(a.__init__.__self__ is a, PacketLog.__new__ is Writer.__new__)
new = BytesIO()
Writer.__init__(a, new, "utf-8")
print(raw.closed, raw.getvalue(), a.buffer is new, a.tag, a.write("乙"))
try: Writer.__init__(a, new, "utf-8", typo=True)
except TypeError as e: print(str(e),a.buffer is new, a.closed)
print(a.detach() is new, new.getvalue(), a.buffer is None)
Writer.__init__(a,raw,encoding="utf-8")
a.close()
print(raw.closed, a.tag, a.closed)

c = Writer.__new__(DecodePort, "not forwarded", experiment=42)
print(type(c) is DecodePort, c.buffer is None, c.encoding is None, c.write.__self__ is c)
try: c.write(42)
except TypeError as e: print(str(e))
try: c.read()
except ValueError as e: print(str(e))
closed = BytesIO()
closed.close()
try: Writer.__init__(c, closed, "UTF8")
except ValueError as e: print(str(e), c.buffer is closed, c.encoding)
try: print(c.errors)
except ValueError as e: print(str(e))
target = BytesIO()
Writer.__init__(c,target,encoding="utf-8")
c.write("lost")
try: Writer.__init__(c,new,"utf-8",newline="!")
except ValueError as e: print(str(e),c.buffer is target,c.encoding,target.getvalue())
try: c.close()
except ValueError as e: print(str(e))
Writer.__init__(c,new,encoding="utf-8",write_through=True)
print(c.write("!"), target.closed, target.getvalue(), c.detach() is new, new.getvalue())
b.close()
