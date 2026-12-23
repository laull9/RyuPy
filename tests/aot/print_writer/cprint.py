"""只调用锁定原版可复用 API；具体库名称不参与运行时选择。"""
from termcolor import cprint
events=[]
class Token(str):
    def __str__(self):
        events.append("text")
        return self
tag=Token("input")
ending=Token("!")
class Sink:
    @property
    def write(self):
        events.append("get")
        def save(value): events.append((value is tag,value is ending))
        return save
    def flush(self): events.append("flush")
cprint(tag,no_color=True,file=Sink(),end=ending,flush=True)
print(events)
