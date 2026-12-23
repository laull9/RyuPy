events=[]
class Protected(ValueError):
    @property
    def __notes__(self):
        events.append("notes getter")
        return []
value=Protected("original")
print(value.__notes__,events)
