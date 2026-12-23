"""用户声明的析构、布局、鸭子流不被当作可调用的受信根协议。"""
import io
events=[]
class Proxy:
    def __init__(self, raw): self.raw = raw
    def readable(self):
        events.append("readable")
        return True
    def writable(self):
        events.append("writable")
        return True
    def seekable(self):
        events.append("seekable")
        return False
    def flush(self): return self.raw.flush()
    def write(self, data): return self.raw.write(data)
    @property
    def closed(self): return self.raw.closed
class Custom(io.TextIOWrapper):
    def __init__(self, src): super().__init__(src, encoding="utf-8")
raw=io.BytesIO()
c=Custom(raw)
proxy=Proxy(io.BytesIO())
try:
    io.TextIOWrapper.__init__(c,proxy,"utf-8")
    print("proxy allowed", c.buffer is proxy)
except NotImplementedError: print("proxy refused", c.buffer is raw)
print(events)
try:
    class Owner(io.TextIOWrapper):
        def __del__(self): events.append("destructor")
    print("destructor allowed")
except NotImplementedError: print("destructor refused")
try:
    class Replace(io.TextIOWrapper):
        def __new__(cls, source): return object.__new__(cls)
    print("allocator allowed")
except NotImplementedError: print("allocator refused")
print(c.write("done"), c.detach() is raw)
