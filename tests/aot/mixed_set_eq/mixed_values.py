def show(a,b):
    print(a==b,a!=b,b==a,b!=a)
    if a==b: print("equal")
    else: print("different")
show(set(),frozenset())
show({1,True,1.0,"x",b"x",None,(1,"a"),frozenset((2,3))},frozenset((True,"x",b"x",None,(1,"a"),frozenset((3,2)))))
show({1,"x"},frozenset(("x",2)))
show({1},frozenset((1,2)))
shared=[float("nan")]
show(set(shared),frozenset(shared))
show(set(shared),frozenset((float("nan"),)))
show({(frozenset((1,2)),3)},frozenset(((frozenset((2,1)),3),)))
show({frozenset((2,3))},frozenset((frozenset((3,4)),)))
