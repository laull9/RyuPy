def relations(a,b):
    result=[]
    for op in range(4):
        try:
            if op==0: result.append(a<b)
            elif op==1: result.append(a<=b)
            elif op==2: result.append(a>b)
            else: result.append(a>=b)
        except TypeError:
            result.append("TypeError")
    print(result)
    try:
        if a<=b: print("branch yes")
        else: print("branch no")
    except TypeError: print("branch TypeError")

relations(set(),set())
relations(set(),{1})
relations({1},set())
relations({1,2},{1,2,3})
relations({1,2},{1,2})
relations({1,3},{1,2})
relations(frozenset((1,)),{1,2})
relations({1,2},frozenset((1,)))
relations(frozenset((1,2)),frozenset((1,2)))
relations({1,True,1.0,"x",b"x",(1,"a"),frozenset((2,3))},{True,"x",b"x",(1,"a"),frozenset((2,3)),None,2.5})
shared=[float("nan")]
relations(set(shared),frozenset(shared))
relations(set(shared),set([float("nan")]))
