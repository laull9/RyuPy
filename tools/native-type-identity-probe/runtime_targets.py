import builtins as b
import collections
from collections.abc import Iterable, Iterator
import io
import types
class dict_keys: pass
class dict_values: pass
class dict_items: pass
class list_iterator: pass
class method: pass
class function: pass
class module: pass
class deque: pass
class OrderedDict: pass
class BytesIO: pass
class C:
    def f(self):return 1
def f():return 2
for fake,actual in [(dict_keys,{}.keys()),(dict_values,{}.values()),(dict_items,{}.items()),(list_iterator,iter([])),(method,C().f),(function,f),(module,collections),(deque,collections.deque()),(OrderedDict,collections.OrderedDict()),(BytesIO,io.BytesIO())]:
    root=b.type(actual)
    x=fake()
    print(fake.__name__,b.type(x) is fake,b.type(x) is root,b.isinstance(x,root),b.issubclass(fake,root),b.isinstance(actual,root),b.issubclass(root,root),b.isinstance(x,Iterable),b.issubclass(fake,Iterator))
print('types',b.isinstance(module(),types.ModuleType),b.isinstance(method(),types.MethodType))
