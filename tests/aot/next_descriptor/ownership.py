"""公开 iter 返回实际另一个 iterator；消费端只取其 next，不二次调用其 iter。"""
events=[]
class Step:
    def __get__(self,obj,owner):
        events.append(("get",owner is Cursor))
        return obj.step
class Cursor:
    __next__=Step()
    def __init__(self):self.remaining=2
    def __iter__(self):events.append("cursor iter");return self
    def step(self):
        if not self.remaining:raise StopIteration("done")
        self.remaining-=1;return self.remaining
class Source:
    def __init__(self):self.cursor=Cursor()
    def __iter__(self):events.append("source iter");return self.cursor
s=Source()
print(iter(s) is s.cursor,next(s.cursor),events)
events.clear()
s=Source()
print(list(s),events)
events.clear()
s=Source()
print([item for item in s],events)
