import collections
import types
for label,value in [('tuple',([1],)),('dict_keys',{}.keys()),('dict_values',{}.values()),('dict_items',{}.items()),('deque',collections.deque()),('defaultdict',collections.defaultdict(int)),('counter',collections.Counter()),('ordereddict',collections.OrderedDict()),('memoryview',memoryview(bytearray(b'x'))),('mappingproxy',types.MappingProxyType({})),('slice',slice(1,2))]:
    try:
        hash(value)
        result='ok'
    except TypeError:
        result='typeerror'
    except ValueError:
        result='valueerror'
    print(label,result)
