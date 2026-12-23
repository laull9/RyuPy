from __future__ import annotations
scale=10
class Annotations:
    import math as calc
    scale: MissingType = 5
    source=(1,2)
    result=(*tuple(value+scale for value in source),int(calc.sqrt(16)))
print(Annotations.__annotations__,Annotations.result,Annotations.scale)
