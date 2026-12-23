import math
print("old",math.sqrt(81),math.fabs(-2.0),math.floor(1.75),math.ceil(-1.25),math.trunc(-1.75),math.log10(100),math.isfinite(1.0),math.isnan(math.nan))
print("pow",math.pow(2,8),pow(5,-1,19),pow(2,100,19))
try:
    math.sqrt(-1)
except ValueError as error:
    print("domain",str(error))
