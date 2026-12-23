for a,b in [(set(),frozenset()),({1},frozenset((True,))),({1,2},frozenset((1,3))),(frozenset((1,2)),{1,2})]:
    print(a==b,a!=b,b==a,b!=a)
