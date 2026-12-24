import math
from math import sqrt as square, floor as lower

print("imports",square is math.sqrt,lower is math.floor)
print("scalar",square(81),math.fabs(-2),math.sin(0),math.cos(0),math.tan(0),math.exp(0),math.pow(4,0.5),abs(math.log(8,2)-3)<1e-12,abs(math.log10(100)-2)<1e-12)
print("bounds",lower(-1.5),math.ceil(-1.5),math.trunc(-1.5),math.isfinite(math.inf),math.isinf(math.inf),math.isnan(math.nan))
for fn,args in ((square,(-1,)),(math.log,(0,)),(math.exp,(10000,)),(math.pow,(-2,0.5))):
    try:
        fn(*args)
    except (ValueError,OverflowError) as error:
        print(type(error).__name__,str(error))
