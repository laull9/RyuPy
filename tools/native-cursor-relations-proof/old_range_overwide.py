from collections.abc import Iterator
for start,stop,step in [(0,2**100,1),(2**63,2**63+1,1),(0,5,2**63),(1,0,2**100)]:
    r=range(start,stop,step); c=iter(r)
    print(type(c).__name__,isinstance(c,Iterator),issubclass(type(c),Iterator),next(c,'empty'))
