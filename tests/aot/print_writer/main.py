"""自定义 writer 每段先解析 write，再转换实际值；不是缓冲好整串才输出。"""
events=[]
class Text(str):
    def __str__(self):
        events.append("text")
        return self
payload=Text("word")
sep=Text("|")
end=Text("!")
class Target:
    generation=0
    @property
    def write(self):
        before=self.generation
        events.append(("lookup",before))
        def consume(item):
            events.append(("write",before,self.generation,item is payload,item is sep,item is end))
        return consume
    @property
    def flush(self):
        events.append("flush lookup")
        return lambda: events.append("flush")
writer=Target()
class Value:
    def __str__(self):
        events.append("value")
        writer.generation+=1
        return payload
class Flush:
    def __bool__(self):
        events.append("flush bool")
        return True
print(Value(),Value(),file=writer,sep=sep,end=end,flush=Flush())
print(events)
events.clear()
print(file=writer,end=sep,flush=Flush())
print(events)
