"""显式两次 close 与离开失败构造的 except 是不同的资源所有权观察点。"""
import io
class Job:
    def __init__(self, sink): self.sink = sink
    def close(self): return self.sink.close()
    def __del__(self): self.close()
one = io.BytesIO()
j = Job(one)
print("manual", j.__del__(), j.close(), one.closed)
two = io.BytesIO()
def release(sink):
    job = Job(sink)
    print("owned",job.sink is sink, sink.closed)
release(two)
print("after return",two.closed)
class Broken(io.TextIOWrapper):
    def __init__(self, sink):
        super().__init__(sink, encoding="utf-8")
        self.write("queued")
        raise ValueError("boom")
three = io.BytesIO()
try: Broken(three)
except ValueError: print("in handler",three.closed)
print("after handler",three.closed)
# 用户显式释放，不能由测试退出或 GC 兜底掩盖前面实际观察到的状态。
two.close()
three.close()
