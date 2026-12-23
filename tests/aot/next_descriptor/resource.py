"""真实文件行消费，通过用户 descriptor 绑定到不同 worker；不假造终止或接收者。"""
with open("lines.txt","w",encoding="utf-8") as f:
    f.write("12\n7\n9\n")
class Worker:
    def __init__(self,stream):self.stream=stream;self.count=0
    def step(self):
        line=self.stream.readline()
        if not line:raise StopIteration("eof")
        self.count+=1;return int(line)
class ReaderSlot:
    def __get__(self,obj,cls):return obj.worker.step
class Reader:
    __next__=ReaderSlot()
    def __init__(self,stream):self.worker=Worker(stream)
    def __iter__(self):return self
with open("lines.txt",encoding="utf-8") as f:
    r=Reader(f)
    print(list(map(lambda value:value*2,r)),r.worker.count,r.worker.stream is f,next(r,"eof"))
print(f.closed)
