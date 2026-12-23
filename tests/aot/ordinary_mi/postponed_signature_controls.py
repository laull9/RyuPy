"""只有真正 future 定义的已支持规范字符串；保留函数对象和实际运行参数，不把提示当约束。"""
CASES=("regular","inverse","decorated","defaults","unknown_call","nonfuture","annotation_call","future_default_call")
ACCEPTED={"regular","inverse","decorated","defaults"}
def graph(case):
    if case not in CASES: raise ValueError(case)
    body="from __future__ import annotations\nclass Root:\n    def read(self,x: int,y: list[Missing] | None=None) -> Unknown: return x\nclass Peer: pass\n"
    entry="from origin import Root,Peer\nfrom join import Both\nprint('ann',Root.read.__annotations__,Both.read is Root.read)\nprint('dynamic',Both().read('non-int'))\n"
    join="from origin import Root,Peer\nclass Both(Root,Peer): pass\n"
    extra={}
    if case=="inverse":
        join=join.replace("Root,Peer):","Peer,Root):")
        entry+="print('ordered',Both.__bases__==(Peer,Root),Both.__mro__==(Both,Peer,Root,object))\n"
    elif case=="decorated":
        body="'doc'\nfrom __future__ import annotations as postponed\nfrom builtins import staticmethod as decorate\nclass Root:\n    @decorate\n    def read(x: list[Missing], *, suffix: 'Ghost'='!') -> Unknown: return x+suffix\nclass Peer: pass\n"
        entry=entry.replace("Both().read('non-int')","Both().read('non-int',suffix='?')")
        body=body.replace("class Peer: pass","class Peer:\n    @property\n    def value(self) -> Missing: return 9")
        entry+="print('property',Peer.value.fget.__annotations__,Both().value)\n"
    elif case=="defaults":
        body="from __future__ import annotations\nclass Root:\n    def read(self,x: Ghost='a',/,*items: Missing,flag: list[T] | None=None,**kwargs: Unknown)->'Last': return x,items,flag,kwargs\nclass Peer: pass\n"
        entry=entry.replace("Both().read('non-int')","Both().read('b',7,flag=False,k=1)")
        entry+="print('defaults',Root.read.__defaults__,Root.read.__kwdefaults__,Both().read())\n"
    elif case=="unknown_call":
        body="from __future__ import annotations\ndef factory(): print('must not execute'); return int\nclass Root:\n    def read(self,x: factory())->Unknown: return x\nclass Peer: pass\n"
    elif case=="nonfuture":
        body="class Root:\n    def read(self,x:int)->int: return x\nclass Peer: pass\n"
    elif case=="annotation_call":
        body="def factory(): print('annotation executed'); return int\nclass Root:\n    def read(self,x:factory())->int: return x\nclass Peer: pass\n"
        entry="print('start')\n"+entry
    elif case=="future_default_call":
        body="from __future__ import annotations\ndef factory(): print('default executed'); return 'fallback'\nclass Root:\n    def read(self,x: int=factory())->Unknown: return x\nclass Peer: pass\n"
        entry="print('start')\n"+entry+"print('default',Both().read())\n"
    return {"origin":body,"join":join,"entry":entry,**extra}
