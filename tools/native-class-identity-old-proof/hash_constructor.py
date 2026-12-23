from collections.abc import Hashable
events=[]
class Eq:
    def __eq__(self,other): return True
class Disabled:
    __hash__=None
class CallableHash:
    def __hash__(self):
        events.append('actual hash')
        return 41
class Raising:
    def __hash__(self):
        events.append('raise')
        raise ValueError('boom')
class Plain: pass
for v in [Eq(),Disabled(),CallableHash(),Raising(),Plain(),1,False,2**100,0.5,complex(0,0.5),[],{},set(),frozenset(),([1],),('a',)]:
    print(type(v).__name__,isinstance(v,Hashable),issubclass(type(v),Hashable))
print('no-hook',events)
print('hash',hash(CallableHash()),events)
try:
    hash(Raising())
except ValueError as e:
    print(str(e),events)
try:
    hash(([1],))
except TypeError:
    print('tuple-hash despite ABC: false')
