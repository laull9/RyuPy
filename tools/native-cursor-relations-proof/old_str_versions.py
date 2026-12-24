from collections.abc import Iterator, Iterable
a=iter('abc')
u=iter('汉字')
print('ascii',type(a).__name__,isinstance(a,Iterator),issubclass(type(a),Iterator),issubclass(type(a),Iterable))
print('unicode',type(u).__name__,isinstance(u,Iterator),issubclass(type(u),Iterator),issubclass(type(u),Iterable))
print('cross',type(a) is type(u),isinstance(a,type(u)),isinstance(u,type(a)),next(a),next(u))
