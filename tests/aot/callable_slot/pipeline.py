"""无继承的第二消费图：把数据交给归集器，可调用对象留作稍后的作业，注册不能运行工厂。"""
def classify(items):
    queued=[]
    data=[]
    for item in items:
        if callable(item): queued.append(item)
        else: data.append(item.value)
    return data, queued
def run(actions):
    result=[]
    for action in actions:
        try: result.append(action(4))
        except (TypeError,ValueError) as error: result.append(type(error).__name__)
    return result
class Record:
    def __init__(self,v): self.value=v
class Multiplier:
    def __init__(self,n): self.n=n
    def __call__(self,x): return self.n*x
class Rule: pass
rule=Rule()
operations=[]
class Switch:
    @property
    def __call__(self):
        operations.append("acquire")
        return Multiplier(3)
Rule.__call__=Multiplier(2)
records,jobs=classify((Record(8),rule,Switch(),Record(11),Multiplier(5)))
print("registered",records,len(jobs),operations)
print("run",run(jobs),operations)
