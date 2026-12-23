def show(a,b):
    try: print(a<b,a<=b,a>b,a>=b)
    except TypeError: print("TypeError")
show([{1}],[{1,2}])
show([{1,3}],[{1,2}])
show(({1},2),({1},3))
show(({1},),({1},2))
