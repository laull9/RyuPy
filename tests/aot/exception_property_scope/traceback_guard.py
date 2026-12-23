events=[]
class Protected(ValueError):
    @property
    def __traceback__(self):
        events.append("traceback getter")
        return 19
value=Protected("original")
print(value.__traceback__,events)
