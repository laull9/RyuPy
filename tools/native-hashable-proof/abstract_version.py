from collections.abc import Hashable
for args,kwargs in [((),{}),((1,),{}),((),{'x':1})]:
    try: Hashable(*args,**kwargs)
    except TypeError as e: print(str(e))
