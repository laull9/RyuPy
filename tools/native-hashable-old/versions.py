from collections.abc import Hashable
import types
for label,value in [('slice',slice(1,2)),('mappingproxy',types.MappingProxyType({}))]:
    print(label,isinstance(value,Hashable),issubclass(type(value),Hashable))
