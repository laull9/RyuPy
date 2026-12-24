from collections.abc import Hashable
v=slice(1,2)
print('slice',isinstance(v,Hashable),issubclass(type(v),Hashable))
