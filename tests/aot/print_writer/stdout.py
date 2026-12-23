"""静态 print 捕获实际 sys.stdout；回调中重绑只影响下次调用。"""
import sys
old=sys.stdout
events=[]
class Tag(str): pass
returned=Tag("keep")
class Value:
    def __str__(self):
        events.append("convert")
        sys.stdout=second
        return returned
class First:
    @property
    def write(self):
        events.append("first lookup")
        return self.sink
    def sink(self,value): events.append(("first",value is returned,value))
class Second:
    def write(self,value): events.append(("second",value is returned,value))
first=First()
second=Second()
sys.stdout=first
try:
    print(Value(),"next",4,True)
    print("later")
finally: sys.stdout=old
print(events)
