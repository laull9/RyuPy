from collections.abc import Hashable
import builtins as b
events=[]
class Plain:pass
class Child(Plain):pass
class Eq(Plain):
    def __eq__(self,other):return True
class Disabled:
    __hash__=None
class Inherited(Disabled):pass
class Restore(Inherited):
    def __hash__(self):
        events.append('hash')
        return 41
class NonCallable:
    __hash__=7
class Raising:
    def __hash__(self):
        events.append('raise')
        raise ValueError('boom')
class Getter:
    @property
    def __hash__(self):
        events.append('get')
        return lambda: 29
class list:pass
class tuple:
    __hash__=None
p=Plain();p.__hash__=None
for label,cls,value in [('plain',Plain,p),('child',Child,Child()),('eq',Eq,Eq()),('disabled',Disabled,Disabled()),('inherited',Inherited,Inherited()),('restore',Restore,Restore()),('noncallable',NonCallable,NonCallable()),('raising',Raising,Raising()),('getter',Getter,Getter()),('samename-list',list,list()),('samename-tuple',tuple,tuple())]:
    print(label,b.isinstance(value,Hashable),b.issubclass(cls,Hashable))
print('no-hooks',events)
print('actual',hash(Restore()),events)
try: hash(Raising())
except ValueError: print('raised',events)
