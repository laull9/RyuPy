from collections.abc import Iterable, Iterator
events=[]
class Cursor:
    def __iter__(self):
        events.append('iter')
        return self
    def __next__(self):
        events.append('next')
        raise StopIteration
class Disabled(Cursor):
    __iter__=None
class OldStyle:
    def __getitem__(self,i): return i
class Plain: pass
for label,v in [('cursor',Cursor()),('disabled',Disabled()),('oldstyle',OldStyle()),('plain',Plain()),('int',1),('list',[]),('dict',{}),('listiter',iter([])),('dictiter',iter({}))]:
    print(label,isinstance(v,Iterable),issubclass(type(v),Iterable),isinstance(v,Iterator),issubclass(type(v),Iterator))
print('no-hook',events)
