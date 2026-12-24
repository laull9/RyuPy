from collections.abc import Hashable
events=[]
class Proxy:
    __hash__=None
    @property
    def __class__(self):
        events.append('class')
        return object
p=Proxy()
print('class',issubclass(Proxy,Hashable),events)
try:
    print('instance',isinstance(p,Hashable),events)
except NotImplementedError:
    print('proxy refused',events)
