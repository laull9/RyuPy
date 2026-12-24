from collections.abc import Iterator, Iterable
cases=[(0,4,1),(-2**63,2**63-1,1),(-2**63,2**63-1,2),(2**63-1,-2**63,-1),(2**63-1,-2**63,-2),(2**63-2,2**63-1,2),(-2**63+1,-2**63,-2),(0,4,2),(1,0,4),(1,0,-2**63)]
small=type(iter(range(2)))
for start,stop,step in cases:
    r=range(start,stop,step); cursor=iter(r); actual=type(cursor)
    print(start,stop,step,actual.__name__,actual is small,isinstance(cursor,Iterator),issubclass(actual,Iterator),issubclass(actual,Iterable),next(cursor,'empty'))
