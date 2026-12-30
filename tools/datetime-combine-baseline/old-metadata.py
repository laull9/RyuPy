from datetime import datetime
f=datetime.fromordinal
print("metadata",type(f).__name__,f.__name__,f.__qualname__,f.__self__ is datetime)
try:
    print("module",f.__module__)
except AttributeError as e:
    print("module-attribute",str(e))
print("saved-equals",f==datetime.fromordinal)
