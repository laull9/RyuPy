"""原版 SortedSet 依赖真实集合键；不同包装不得令同一订阅重复或不可移除。"""
from sortedcontainers import SortedSet
class User:
    def __init__(self,n): self.n=n
    def deliver(self): return self.n
def order(callback): return callback.__self__.n
a=User(3)
b=User(7)
q=SortedSet([a.deliver,b.deliver,a.deliver],key=order)
print(len(q),[action() for action in q],a.deliver in q,b.deliver in q)
q.discard(a.deliver)
print(len(q),[action() for action in q],a.deliver in q,b.deliver in q)
