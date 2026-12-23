events=[]
marker=LookupError("generator marker")
def yield_value(n):
    events.append(n)
    if n==2:
        raise marker
    return n
class Lazy:
    stream=(yield_value(n) for n in (1,2,3))
print(events,next(Lazy.stream))
try:
    next(Lazy.stream)
except LookupError as error:
    print(error is marker,str(error))
print(next(Lazy.stream,"done"),events)
