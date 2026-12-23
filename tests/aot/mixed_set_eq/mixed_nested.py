def show(a,b):
    try: print(a<b,a<=b,a>b,a>=b)
    except TypeError: print("TypeError")
show((frozenset((1,)),2),({1},3))
show(({1},),(frozenset((1,)),2))
