# gcd/lcm 采用任意精度整数和真实类型级索引协议，不转float。
import math
import warnings
events=[]
class FlagIndex:
    def __index__(self):
        events.append("flag")
        return True
class Later:
    def __index__(self):
        events.append("later")
        return 9
for name,f in (("gcd",math.gcd),("lcm",math.lcm)):
    events.clear()
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        print(name,"direct bool",f(True,False),len(log))
        print(name,"callback",f(FlagIndex(),Later()),events,len(log),log[0].category is DeprecationWarning,str(log[0].message))
    events.clear()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            f(FlagIndex(),Later())
        except DeprecationWarning as error:
            print(name,"warning first",str(error),events)
